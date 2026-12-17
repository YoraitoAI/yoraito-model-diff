"""Reports: console, Markdown, HTML, JSON, PDF.

Every format renders from a ``schema.DiffReport`` -- the single result object. Nothing here
recomputes a diff.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from yoraito_model_diff.errors import FeatureUnavailable
from yoraito_model_diff.formula import compare_formulas, summarize_formula_change
from yoraito_model_diff.schema import Change, DiffReport

# Display caps (JSON is never capped)
CONSOLE_MAX = 100
MARKDOWN_MAX_PER_SHEET = 50
HTML_MAX_PER_SHEET = 100
PDF_MAX_PER_SHEET = 50


def _by_sheet(report: DiffReport) -> dict[str, list[Change]]:
    grouped: dict[str, list[Change]] = {}
    for change in report.changes:
        grouped.setdefault(change.sheet, []).append(change)
    return grouped


def _num(value):
    """A float as a person reads it: binary noise such as 1400000.0000000002 removed by keeping 15 significant
    digits (what a double holds reliably). Display only; the JSON report keeps the exact values."""
    if isinstance(value, float) and value == value and abs(value) != float("inf"):
        return float(format(value, ".15g"))
    return value


def _shown(value) -> str:
    return "" if value is None else str(_num(value))


def _rep(value) -> str:
    """Console form: text quoted as before, numbers without float noise."""
    return repr(_num(value))


TYPED_VALUE = "(typed value)"


def _labelled(address: str, item) -> str:
    """'P&L!C2 (Revenue, Q2)': the address with the text that labels its row and column, when there is any."""
    found = [x for x in (getattr(item, "row_label", None), getattr(item, "col_label", None)) if x]
    return f"{address} ({', '.join(found)})" if found else address


def _formula_shown(formula: str | None) -> str:
    """A side without a formula held a typed value (or nothing): say so instead of printing None."""
    return formula if formula else TYPED_VALUE


def _sheet_lines(report: DiffReport) -> tuple[list[str], list[str]]:
    """Sheets in both files, split into those with something to look at and those with none.
    (``sheets.unchanged`` in the JSON means "in both files under the same name", not "no changes".)"""
    touched = {c.sheet for c in report.changes} | {s.sheet for s in report.structure} | {
        e.sheet for e in report.value_effects}
    with_changes = [n for n in report.sheets.unchanged if n in touched]
    without = [n for n in report.sheets.unchanged if n not in touched]
    return with_changes, without


def _old(c: Change):
    """What to show for the old side: the value, or the formula when the file has no saved value."""
    return c.old_value if c.old_value is not None else c.old_formula


def _new(c: Change):
    return c.new_value if c.new_value is not None else c.new_formula


EFFECTS_MAX = 25


def _effects_title(report: DiffReport) -> str:
    return f"Values that moved without their formula changing ({len(report.value_effects)})"


def _structure_line(s) -> str:
    axis, action = s.kind.split("_")
    unit = axis if s.count == 1 else axis + "s"
    where = f"{axis} {s.index}"
    if action == "moved":
        text = f"{s.count} {unit} moved from {axis} {s.from_index} to {where}"
    elif action == "inserted":
        text = f"{s.count} {unit} inserted at {where}"
    else:
        text = f"{s.count} {unit} deleted at {where}"
    detail = "empty" if s.blank else f"{s.affected_cells} cells" + (f", {s.range}" if s.range else "")
    return f"{s.sheet}: {text} ({detail})"


# ----------------------------------------------------------------------- console

def generate_console(report: DiffReport, show_formulas: bool = False, show_shifts: bool = False,
                     show_impact: bool = False) -> str:
    """Plain-text report (no colour)."""
    f = report.files
    lines = [
        f"File A: {f.a.name} ({f.a.sheets} sheets, {f.a.cells} cells)",
        f"File B: {f.b.name} ({f.b.sheets} sheets, {f.b.cells} cells)",
        "",
    ]
    if report.sheets.added:
        lines.append(f"Sheets added: {', '.join(report.sheets.added)}")
    if report.sheets.removed:
        lines.append(f"Sheets removed: {', '.join(report.sheets.removed)}")
    if report.sheets.renamed:
        lines.append("Sheets renamed: " + ", ".join(f"{r.old} -> {r.new}" for r in report.sheets.renamed))
    with_changes, without = _sheet_lines(report)
    if with_changes:
        lines.append(f"Sheets with changes: {', '.join(with_changes)}")
    if without:
        lines.append(f"Sheets with no changes: {', '.join(without)}")
    lines.append("")

    s = report.summary
    lines.append(f"Total changes: {s.total_changes}")
    lines.append(f"  Cells changed: {s.cells_changed}")
    lines.append(f"  Cells added: {s.cells_added}")
    lines.append(f"  Cells removed: {s.cells_removed}")
    if s.cells_format_changed:
        lines.append(f"  Format changed: {s.cells_format_changed}")
    lines.append("")

    nr = report.named_ranges
    if nr.added or nr.removed or nr.changed:
        lines.append("Named ranges:")
        lines += [f"  + {name}" for name in nr.added]
        lines += [f"  - {name}" for name in nr.removed]
        lines += [f"  ~ {c.name}: {c.old_ref} -> {c.new_ref}" for c in nr.changed]
        lines.append("")

    for w in report.warnings:
        lines.append(f"Note: {w}")
    if report.warnings:
        lines.append("")

    if report.checks:
        lines.append("Checks — look at these before trusting the result:")
        lines += [f"  [{c.severity}] {c.message}" for c in report.checks]
        lines.append("")

    if report.value_effects:
        lines.append(f"{_effects_title(report)}:")
        for e in report.value_effects[:EFFECTS_MAX]:
            lines.append(f"  {_labelled(f'{e.sheet}!{e.cell}', e)}: {_rep(e.old_value)} -> {_rep(e.new_value)}")
        if len(report.value_effects) > EFFECTS_MAX:
            lines.append(f"  ... and {len(report.value_effects) - EFFECTS_MAX} more")
        lines.append("")

    if show_shifts:
        lines.append("Shifted references:")
        lines += [f"  {_structure_line(x)}" for x in report.structure] or ["  No row or column shifts detected"]
        lines.append("")

    if show_formulas:
        lines.append("Formula changes:")
        found = False
        for c in report.changes:
            if c.old_formula or c.new_formula:
                fc = compare_formulas(c.old_formula, c.new_formula)
                if fc:
                    lines.append(f"  {c.sheet}!{c.cell}: {summarize_formula_change(fc)}")
                    found = True
        if not found:
            lines.append("  None")
        lines.append("")

    if show_impact:
        lines.append("Impact analysis:")
        shown = False
        for imp in report.impact:
            if imp.impact_count > 0:
                shown = True
                lines.append(f"  {imp.sheet}!{imp.cell}: {imp.impact_count} dependent(s)"
                             f"{' (HIGH IMPACT)' if imp.is_high_impact else ''}")
                for chain in imp.impact_chain[:3]:
                    lines.append(f"    chain: {' -> '.join(chain)}")
        if not shown:
            lines.append("  No downstream dependents found.")
        lines.append("")

    if report.changes:
        lines.append("Changes:")
        for c in report.changes[:CONSOLE_MAX]:
            where = _labelled(f"{c.sheet}!{c.cell}", c)
            if c.type == "changed":
                line = f"  {where}: {_rep(_old(c))} -> {_rep(_new(c))}"
                if c.old_formula or c.new_formula:
                    line += f"  (formula: {_formula_shown(c.old_formula)} -> {_formula_shown(c.new_formula)})"
                lines.append(line)
            elif c.type == "added":
                lines.append(f"  {where}: + {_rep(_new(c))}")
            elif c.type == "removed":
                lines.append(f"  {where}: - {_rep(_old(c))}")
            elif c.type == "format_changed":
                lines.append(f"  {where}: format {c.old_format} -> {c.new_format}")
        if len(report.changes) > CONSOLE_MAX:
            lines.append(f"  ... and {len(report.changes) - CONSOLE_MAX} more changes")
    return "\n".join(lines)


# ---------------------------------------------------------------------- markdown

def _escape_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def generate_markdown(report: DiffReport) -> str:
    s = report.summary
    lines = [
        "# Model Diff Report", "",
        f"**File A:** {report.files.a.name}",
        f"**File B:** {report.files.b.name}",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", "",
        "## Summary", "",
        "| Metric | Count |", "|---|---|",
        f"| Total changes | {s.total_changes} |",
        f"| Cells changed | {s.cells_changed} |",
        f"| Cells added | {s.cells_added} |",
        f"| Cells removed | {s.cells_removed} |",
    ]
    if s.cells_format_changed:
        lines.append(f"| Format changed | {s.cells_format_changed} |")
    lines.append("")

    if report.sheets.added:
        lines.append(f"**Sheets added:** {', '.join(report.sheets.added)}")
    if report.sheets.removed:
        lines.append(f"**Sheets removed:** {', '.join(report.sheets.removed)}")
    if report.sheets.renamed:
        lines.append("**Sheets renamed:** " + ", ".join(f"{r.old} -> {r.new}" for r in report.sheets.renamed))
    with_changes, without = _sheet_lines(report)
    if with_changes:
        lines.append(f"**Sheets with changes:** {', '.join(with_changes)}")
    if without:
        lines.append(f"**Sheets with no changes:** {', '.join(without)}")
    lines.append("")

    nr = report.named_ranges
    if nr.added or nr.removed or nr.changed:
        lines += ["## Named Ranges", ""]
        lines += [f"- **Added:** {name}" for name in nr.added]
        lines += [f"- **Removed:** {name}" for name in nr.removed]
        lines += [f"- **Changed:** {c.name}: `{c.old_ref}` -> `{c.new_ref}`" for c in nr.changed]
        lines.append("")

    if report.structure:
        lines += ["## Structure", ""] + [f"- {_structure_line(x)}" for x in report.structure] + [""]

    if report.checks:
        lines += ["## Checks", ""] + [f"- **[{c.severity}]** {c.message}" for c in report.checks] + [""]

    if report.warnings:
        lines += ["## Notes", ""] + [f"- {w}" for w in report.warnings] + [""]

    if report.value_effects:
        lines += [f"## {_effects_title(report)}", "", "| Cell | Old Value | New Value |", "|---|---|---|"]
        for e in report.value_effects[:EFFECTS_MAX]:
            lines.append(f"| {_escape_md(_labelled(f'{e.sheet}!{e.cell}', e))} | {_escape_md(_shown(e.old_value))} | {_escape_md(_shown(e.new_value))} |")
        if len(report.value_effects) > EFFECTS_MAX:
            lines.append(f"| ... | {len(report.value_effects) - EFFECTS_MAX} more | |")
        lines.append("")

    if report.changes:
        lines += ["## Changes", ""]
        for sheet, changes in _by_sheet(report).items():
            lines += [f"### {sheet}", "", "| Cell | Change | Old Value | New Value |", "|---|---|---|---|"]
            for c in changes[:MARKDOWN_MAX_PER_SHEET]:
                if c.type == "changed":
                    lines.append(f"| {_escape_md(_labelled(c.cell, c))} | Changed | {_escape_md(_shown(_old(c)))} | {_escape_md(_shown(_new(c)))} |")
                    if c.old_formula or c.new_formula:
                        old_f = f"`{c.old_formula}`" if c.old_formula else TYPED_VALUE
                        new_f = f"`{c.new_formula}`" if c.new_formula else TYPED_VALUE
                        lines.append(f"| | Formula | {old_f} | {new_f} |")
                elif c.type == "added":
                    lines.append(f"| {_escape_md(_labelled(c.cell, c))} | Added | | {_escape_md(_shown(_new(c)))} |")
                elif c.type == "removed":
                    lines.append(f"| {_escape_md(_labelled(c.cell, c))} | Removed | {_escape_md(_shown(_old(c)))} | |")
                elif c.type == "format_changed":
                    lines.append(f"| {_escape_md(_labelled(c.cell, c))} | Format | {c.old_format} | {c.new_format} |")
            if len(changes) > MARKDOWN_MAX_PER_SHEET:
                lines.append(f"| ... | ... | {len(changes) - MARKDOWN_MAX_PER_SHEET} more changes | |")
            lines.append("")
    return "\n".join(lines)


# -------------------------------------------------------------------------- json

def generate_json(report: DiffReport) -> str:
    """The result exactly as validated: the schema in docs/result.schema.json. Never truncated."""
    return report.model_dump_json(indent=2)


# -------------------------------------------------------------------------- html

def _html_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def generate_html(report: DiffReport) -> str:
    e = _html_escape
    s = report.summary
    h = [
        "<!DOCTYPE html>",
        "<html><head><meta charset='utf-8'><title>Model Diff Report</title>",
        "<style>",
        "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 20px; background: #FAF8F3; color: #10192E; }",
        "h1 { font-family: 'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif; font-weight: 800; color: #10192E; }",
        "h2 { color: #10192E; margin-top: 20px; padding-bottom: 4px; border-bottom: 2px solid #D9A441; }",
        "table { border-collapse: collapse; width: 100%; margin: 10px 0; }",
        "th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }",
        "th { background: #f0f0f0; }",
        ".changed { background: #fff3cd; }",
        ".added { background: #d4edda; }",
        ".removed { background: #f8d7da; }",
        ".format { background: #e2e3e5; }",
        "</style></head><body>",
        "<h1>Model Diff Report</h1>",
        f"<p><strong>File A:</strong> {e(report.files.a.name)}</p>",
        f"<p><strong>File B:</strong> {e(report.files.b.name)}</p>",
        f"<p><strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>",
        "<h2>Summary</h2>",
        "<table>",
        "<tr><th>Metric</th><th>Count</th></tr>",
        f"<tr><td>Total changes</td><td>{s.total_changes}</td></tr>",
        f"<tr><td>Cells changed</td><td>{s.cells_changed}</td></tr>",
        f"<tr><td>Cells added</td><td>{s.cells_added}</td></tr>",
        f"<tr><td>Cells removed</td><td>{s.cells_removed}</td></tr>",
    ]
    if s.cells_format_changed:
        h.append(f"<tr><td>Format changed</td><td>{s.cells_format_changed}</td></tr>")
    h.append("</table>")

    if report.sheets.added:
        h.append(f"<p><strong>Sheets added:</strong> {e(', '.join(report.sheets.added))}</p>")
    if report.sheets.removed:
        h.append(f"<p><strong>Sheets removed:</strong> {e(', '.join(report.sheets.removed))}</p>")
    if report.sheets.renamed:
        h.append("<p><strong>Sheets renamed:</strong> "
                 + e(", ".join(f"{r.old} -> {r.new}" for r in report.sheets.renamed)) + "</p>")
    with_changes, without = _sheet_lines(report)
    if with_changes:
        h.append(f"<p><strong>Sheets with changes:</strong> {e(', '.join(with_changes))}</p>")
    if without:
        h.append(f"<p><strong>Sheets with no changes:</strong> {e(', '.join(without))}</p>")
    if report.checks:
        # The shareable report carries the same checks as the console and Markdown ones.
        h.append("<h2>Checks</h2><ul>")
        h += [f"<li><strong>[{e(c.severity)}]</strong> {e(c.message)}</li>" for c in report.checks]
        h.append("</ul>")

    nr = report.named_ranges
    if nr.added or nr.removed or nr.changed:
        h.append("<h2>Named Ranges</h2><ul>")
        h += [f"<li><span class='added'>+ {e(name)}</span></li>" for name in nr.added]
        h += [f"<li><span class='removed'>- {e(name)}</span></li>" for name in nr.removed]
        h += [f"<li><span class='changed'>~ {e(c.name)}: {e(c.old_ref)} -&gt; {e(c.new_ref)}</span></li>" for c in nr.changed]
        h.append("</ul>")

    if report.structure:
        h.append("<h2>Structure</h2><ul>" + "".join(f"<li>{e(_structure_line(x))}</li>" for x in report.structure) + "</ul>")
    if report.warnings:
        h.append("<h2>Notes</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in report.warnings) + "</ul>")
    if report.value_effects:
        h.append(f"<h2>{e(_effects_title(report))}</h2><table><tr><th>Cell</th><th>Old Value</th><th>New Value</th></tr>")
        for fx in report.value_effects[:EFFECTS_MAX]:
            h.append(f"<tr class='changed'><td>{e(_labelled(fx.sheet + '!' + fx.cell, fx))}</td><td>{e(_shown(fx.old_value))}</td><td>{e(_shown(fx.new_value))}</td></tr>")
        h.append("</table>")

    if report.changes:
        h.append("<h2>Changes</h2>")
        for sheet, changes in _by_sheet(report).items():
            h.append(f"<h3>{e(sheet)}</h3><table>")
            h.append("<tr><th>Cell</th><th>Change</th><th>Old Value</th><th>New Value</th></tr>")
            for c in changes[:HTML_MAX_PER_SHEET]:
                cell = e(_labelled(c.cell, c))
                if c.type == "changed":
                    h.append(f"<tr class='changed'><td>{cell}</td><td>Changed</td><td>{e(_shown(_old(c)))}</td><td>{e(_shown(_new(c)))}</td></tr>")
                    if c.old_formula or c.new_formula:
                        h.append(f"<tr class='changed'><td></td><td>Formula</td><td><code>{e(_formula_shown(c.old_formula))}</code></td><td><code>{e(_formula_shown(c.new_formula))}</code></td></tr>")
                elif c.type == "added":
                    h.append(f"<tr class='added'><td>{cell}</td><td>Added</td><td></td><td>{e(_shown(_new(c)))}</td></tr>")
                elif c.type == "removed":
                    h.append(f"<tr class='removed'><td>{cell}</td><td>Removed</td><td>{e(_shown(_old(c)))}</td><td></td></tr>")
                elif c.type == "format_changed":
                    h.append(f"<tr class='format'><td>{cell}</td><td>Format</td><td>{e(_shown(c.old_format))}</td><td>{e(_shown(c.new_format))}</td></tr>")
            h.append("</table>")
            if len(changes) > HTML_MAX_PER_SHEET:
                h.append(f"<p>... and {len(changes) - HTML_MAX_PER_SHEET} more changes</p>")
    h.append("</body></html>")
    return "\n".join(h)


# --------------------------------------------------------------------------- pdf

def generate_pdf(report: DiffReport, output_path: str) -> None:
    """PDF via reportlab (an optional dependency)."""
    try:
        from reportlab.lib.colors import HexColor
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        raise FeatureUnavailable("PDF export needs the reportlab package. "
                                 "Install with: pip install \"yoraito-model-diff[pdf]\"")

    def esc(text) -> str:  # reportlab Paragraph parses a mini-markup
        return _html_escape(str(text))

    doc = SimpleDocTemplate(output_path, pagesize=letter, rightMargin=0.75 * inch, leftMargin=0.75 * inch,
                            topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Title"], fontSize=18, spaceAfter=6, textColor=HexColor("#10192E"))
    heading_style = ParagraphStyle("Heading", parent=styles["Heading2"], fontSize=13, spaceBefore=12, spaceAfter=6, textColor=HexColor("#10192E"))
    s = report.summary

    story = [
        Paragraph("Model Diff Report", title_style),
        Paragraph(f"File A: {esc(report.files.a.name)}", styles["Normal"]),
        Paragraph(f"File B: {esc(report.files.b.name)}", styles["Normal"]),
        Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph("Summary", heading_style),
    ]
    rows = [["Metric", "Count"], ["Total changes", str(s.total_changes)], ["Cells changed", str(s.cells_changed)],
            ["Cells added", str(s.cells_added)], ["Cells removed", str(s.cells_removed)]]
    if s.cells_format_changed:
        rows.append(["Format changed", str(s.cells_format_changed)])
    t = Table(rows, colWidths=[2 * inch, 1 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#10192E")), ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("#FAF8F3")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#dee2e6")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [t, Spacer(1, 12)]

    if report.changes:
        story.append(Paragraph("Changes", heading_style))
        for sheet, changes in _by_sheet(report).items():
            story.append(Paragraph(esc(sheet), ParagraphStyle("Sheet", parent=styles["Heading3"], fontSize=11, spaceBefore=8, spaceAfter=4)))
            data = [["Cell", "Change", "Old Value", "New Value"]]
            for c in changes[:PDF_MAX_PER_SHEET]:
                if c.type == "changed":
                    data.append([c.cell, "Changed", _shown(_old(c))[:30], _shown(_new(c))[:30]])
                elif c.type == "added":
                    data.append([c.cell, "Added", "", _shown(_new(c))[:30]])
                elif c.type == "removed":
                    data.append([c.cell, "Removed", _shown(_old(c))[:30], ""])
                elif c.type == "format_changed":
                    data.append([c.cell, "Format", _shown(c.old_format), _shown(c.new_format)])
            tbl = Table(data, colWidths=[0.8 * inch, 0.8 * inch, 2 * inch, 2 * inch])
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), HexColor("#e9ecef")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#dee2e6")),
                ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.append(tbl)
            if len(changes) > PDF_MAX_PER_SHEET:
                story.append(Paragraph(f"... and {len(changes) - PDF_MAX_PER_SHEET} more changes", styles["Normal"]))
    doc.build(story)


# ------------------------------------------------------------------------ writer

def write_report(report: DiffReport, output_path: str | None, format: str = "console") -> None:
    """Write a report to a file (UTF-8), or print it for ``console``."""
    if format == "console":
        print(generate_console(report))
    elif format == "markdown":
        Path(output_path).write_text(generate_markdown(report), encoding="utf-8")
    elif format == "html":
        Path(output_path).write_text(generate_html(report), encoding="utf-8")
    elif format == "json":
        Path(output_path).write_text(generate_json(report), encoding="utf-8")
    elif format == "pdf":
        generate_pdf(report, output_path)
    else:
        raise ValueError(f"Unknown format: {format}")
