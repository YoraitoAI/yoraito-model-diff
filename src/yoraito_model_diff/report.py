"""Diff report generation: console, HTML, Markdown, JSON, PDF."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from yoraito_model_diff.diff import DiffResult, CellChange
from yoraito_model_diff.errors import FeatureUnavailable


def generate_console(result: DiffResult, show_formulas: bool = False, show_shifts: bool = False) -> str:
    """Generate colored console output."""
    lines = []
    lines.append(f"File A: {result.file_a}")
    lines.append(f"File B: {result.file_b}")
    lines.append("")

    if result.sheets_added:
        lines.append(f"Sheets added: {', '.join(result.sheets_added)}")
    if result.sheets_removed:
        lines.append(f"Sheets removed: {', '.join(result.sheets_removed)}")
    if result.sheets_renamed:
        lines.append("Sheets renamed: " + ", ".join(f"{o} -> {n}" for o, n in result.sheets_renamed))
    if result.sheets_unchanged:
        lines.append(f"Sheets unchanged: {', '.join(result.sheets_unchanged)}")
    lines.append("")

    lines.append(f"Total changes: {result.total_changes}")
    lines.append(f"  Cells changed: {result.cells_changed}")
    lines.append(f"  Cells added: {result.cells_added}")
    lines.append(f"  Cells removed: {result.cells_removed}")
    if result.cells_format_changed:
        lines.append(f"  Format changed: {result.cells_format_changed}")
    lines.append("")

    if result.named_ranges_added or result.named_ranges_removed or result.named_ranges_changed:
        lines.append("Named ranges:")
        for name in result.named_ranges_added:
            lines.append(f"  + {name}")
        for name in result.named_ranges_removed:
            lines.append(f"  - {name}")
        for name, old_ref, new_ref in result.named_ranges_changed:
            lines.append(f"  ~ {name}: {old_ref} -> {new_ref}")
        lines.append("")

    if result.cell_changes:
        lines.append("Changes:")
        for change in result.cell_changes[:100]:
            if change.change_type == "changed":
                line = f"  {change.sheet}!{change.cell_ref}: {change.old_value!r} -> {change.new_value!r}"
                if change.old_formula or change.new_formula:
                    line += f"  (formula: {change.old_formula} -> {change.new_formula})"
                lines.append(line)
            elif change.change_type == "added":
                lines.append(f"  {change.sheet}!{change.cell_ref}: + {change.new_value!r}")
            elif change.change_type == "removed":
                lines.append(f"  {change.sheet}!{change.cell_ref}: - {change.old_value!r}")
            elif change.change_type == "format_changed":
                lines.append(f"  {change.sheet}!{change.cell_ref}: format {change.old_format} -> {change.new_format}")
        if len(result.cell_changes) > 100:
            lines.append(f"  ... and {len(result.cell_changes) - 100} more changes")

    return "\n".join(lines)


def generate_markdown(result: DiffResult) -> str:
    """Generate Markdown report."""
    lines = []
    lines.append("# Model Diff Report")
    lines.append("")
    lines.append(f"**File A:** {result.file_a}")
    lines.append(f"**File B:** {result.file_b}")
    lines.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## Summary")
    lines.append("")
    lines.append(f"| Metric | Count |")
    lines.append(f"|---|---|")
    lines.append(f"| Total changes | {result.total_changes} |")
    lines.append(f"| Cells changed | {result.cells_changed} |")
    lines.append(f"| Cells added | {result.cells_added} |")
    lines.append(f"| Cells removed | {result.cells_removed} |")
    if result.cells_format_changed:
        lines.append(f"| Format changed | {result.cells_format_changed} |")
    lines.append("")

    if result.sheets_added:
        lines.append(f"**Sheets added:** {', '.join(result.sheets_added)}")
    if result.sheets_removed:
        lines.append(f"**Sheets removed:** {', '.join(result.sheets_removed)}")
    if result.sheets_renamed:
        lines.append("**Sheets renamed:** " + ", ".join(f"{o} -> {n}" for o, n in result.sheets_renamed))
    if result.sheets_unchanged:
        lines.append(f"**Sheets unchanged:** {', '.join(result.sheets_unchanged)}")
    lines.append("")

    if result.named_ranges_added or result.named_ranges_removed or result.named_ranges_changed:
        lines.append("## Named Ranges")
        lines.append("")
        for name in result.named_ranges_added:
            lines.append(f"- **Added:** {name}")
        for name in result.named_ranges_removed:
            lines.append(f"- **Removed:** {name}")
        for name, old_ref, new_ref in result.named_ranges_changed:
            lines.append(f"- **Changed:** {name}: `{old_ref}` -> `{new_ref}`")
        lines.append("")

    if result.cell_changes:
        lines.append("## Changes")
        lines.append("")

        # Group by sheet
        by_sheet: dict[str, list[CellChange]] = {}
        for change in result.cell_changes:
            by_sheet.setdefault(change.sheet, []).append(change)

        for sheet, changes in by_sheet.items():
            lines.append(f"### {sheet}")
            lines.append("")
            lines.append("| Cell | Change | Old Value | New Value |")
            lines.append("|---|---|---|---|")
            for change in changes[:50]:
                if change.change_type == "changed":
                    old_val = _escape_md(str(change.old_value)) if change.old_value is not None else ""
                    new_val = _escape_md(str(change.new_value)) if change.new_value is not None else ""
                    lines.append(f"| {change.cell_ref} | Changed | {old_val} | {new_val} |")
                    if change.old_formula or change.new_formula:
                        lines.append(f"| | Formula | `{change.old_formula}` | `{change.new_formula}` |")
                elif change.change_type == "added":
                    new_val = _escape_md(str(change.new_value)) if change.new_value is not None else ""
                    lines.append(f"| {change.cell_ref} | Added | | {new_val} |")
                elif change.change_type == "removed":
                    old_val = _escape_md(str(change.old_value)) if change.old_value is not None else ""
                    lines.append(f"| {change.cell_ref} | Removed | {old_val} | |")
                elif change.change_type == "format_changed":
                    lines.append(f"| {change.cell_ref} | Format | {change.old_format} | {change.new_format} |")
            if len(changes) > 50:
                lines.append(f"| ... | ... | {len(changes) - 50} more changes | |")
            lines.append("")

    return "\n".join(lines)


def _escape_md(text: str) -> str:
    """Escape markdown special characters."""
    return text.replace("|", "\\|").replace("\n", " ")


def generate_json(result: DiffResult) -> str:
    """Generate JSON export."""
    data = {
        "file_a": result.file_a,
        "file_b": result.file_b,
        "hash_a": result.hash_a,
        "hash_b": result.hash_b,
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
            "renamed": [{"old": o, "new": n} for o, n in result.sheets_renamed],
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
                "old_format": c.old_format,
                "new_format": c.new_format,
            }
            for c in result.cell_changes
        ],
    }
    return json.dumps(data, indent=2, default=str)


def _json_safe(value: Any) -> Any:
    """Convert value to JSON-safe type."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def generate_html(result: DiffResult) -> str:
    """Generate HTML report with side-by-side view."""
    html = []
    html.append("<!DOCTYPE html>")
    html.append("<html><head><meta charset='utf-8'><title>Model Diff Report</title>")
    html.append("<style>")
    html.append("body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 20px; }")
    html.append("h1 { color: #1a1a2e; }")
    html.append("h2 { color: #4361ee; margin-top: 20px; }")
    html.append("table { border-collapse: collapse; width: 100%; margin: 10px 0; }")
    html.append("th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }")
    html.append("th { background: #f0f0f0; }")
    html.append(".changed { background: #fff3cd; }")
    html.append(".added { background: #d4edda; }")
    html.append(".removed { background: #f8d7da; }")
    html.append(".format { background: #e2e3e5; }")
    html.append(".summary { font-weight: bold; }")
    html.append("</style></head><body>")
    html.append("<h1>Model Diff Report</h1>")
    html.append(f"<p><strong>File A:</strong> {_html_escape(result.file_a)}</p>")
    html.append(f"<p><strong>File B:</strong> {_html_escape(result.file_b)}</p>")
    html.append(f"<p><strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>")

    html.append("<h2>Summary</h2>")
    html.append("<table>")
    html.append("<tr><th>Metric</th><th>Count</th></tr>")
    html.append(f"<tr><td>Total changes</td><td>{result.total_changes}</td></tr>")
    html.append(f"<tr><td>Cells changed</td><td>{result.cells_changed}</td></tr>")
    html.append(f"<tr><td>Cells added</td><td>{result.cells_added}</td></tr>")
    html.append(f"<tr><td>Cells removed</td><td>{result.cells_removed}</td></tr>")
    if result.cells_format_changed:
        html.append(f"<tr><td>Format changed</td><td>{result.cells_format_changed}</td></tr>")
    html.append("</table>")

    if result.sheets_added:
        html.append(f"<p><strong>Sheets added:</strong> {_html_escape(', '.join(result.sheets_added))}</p>")
    if result.sheets_removed:
        html.append(f"<p><strong>Sheets removed:</strong> {_html_escape(', '.join(result.sheets_removed))}</p>")
    if result.sheets_renamed:
        renamed = ", ".join(f"{o} -> {n}" for o, n in result.sheets_renamed)
        html.append(f"<p><strong>Sheets renamed:</strong> {_html_escape(renamed)}</p>")

    if result.named_ranges_added or result.named_ranges_removed or result.named_ranges_changed:
        html.append("<h2>Named Ranges</h2>")
        html.append("<ul>")
        for name in result.named_ranges_added:
            html.append(f"<li><span class='added'>+ {_html_escape(name)}</span></li>")
        for name in result.named_ranges_removed:
            html.append(f"<li><span class='removed'>- {_html_escape(name)}</span></li>")
        for name, old_ref, new_ref in result.named_ranges_changed:
            html.append(f"<li><span class='changed'>~ {_html_escape(name)}: {_html_escape(old_ref)} -&gt; {_html_escape(new_ref)}</span></li>")
        html.append("</ul>")

    if result.cell_changes:
        html.append("<h2>Changes</h2>")

        by_sheet: dict[str, list[CellChange]] = {}
        for change in result.cell_changes:
            by_sheet.setdefault(change.sheet, []).append(change)

        for sheet, changes in by_sheet.items():
            html.append(f"<h3>{_html_escape(sheet)}</h3>")
            html.append("<table>")
            html.append("<tr><th>Cell</th><th>Change</th><th>Old Value</th><th>New Value</th></tr>")
            for change in changes[:100]:
                css_class = change.change_type.replace("_", "-")
                if change.change_type == "changed":
                    html.append(f"<tr class='{css_class}'><td>{_html_escape(change.cell_ref)}</td><td>Changed</td><td>{_html_escape(str(change.old_value))}</td><td>{_html_escape(str(change.new_value))}</td></tr>")
                    if change.old_formula or change.new_formula:
                        html.append(f"<tr class='{css_class}'><td></td><td>Formula</td><td><code>{_html_escape(str(change.old_formula))}</code></td><td><code>{_html_escape(str(change.new_formula))}</code></td></tr>")
                elif change.change_type == "added":
                    html.append(f"<tr class='added'><td>{_html_escape(change.cell_ref)}</td><td>Added</td><td></td><td>{_html_escape(str(change.new_value))}</td></tr>")
                elif change.change_type == "removed":
                    html.append(f"<tr class='removed'><td>{_html_escape(change.cell_ref)}</td><td>Removed</td><td>{_html_escape(str(change.old_value))}</td><td></td></tr>")
                elif change.change_type == "format_changed":
                    html.append(f"<tr class='format'><td>{_html_escape(change.cell_ref)}</td><td>Format</td><td>{_html_escape(str(change.old_format))}</td><td>{_html_escape(str(change.new_format))}</td></tr>")
            html.append("</table>")
            if len(changes) > 100:
                html.append(f"<p>... and {len(changes) - 100} more changes</p>")

    html.append("</body></html>")
    return "\n".join(html)


def _html_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def generate_pdf(result: DiffResult, output_path: str) -> None:
    """Generate PDF report using reportlab."""
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib.colors import HexColor
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError:
        raise FeatureUnavailable("PDF export needs the reportlab package. "
                                 "Install with: pip install \"yoraito-model-diff[pdf]\"")

    doc = SimpleDocTemplate(output_path, pagesize=letter, rightMargin=0.75*inch, leftMargin=0.75*inch, topMargin=0.75*inch, bottomMargin=0.75*inch)
    styles = getSampleStyleSheet()
    story = []

    title_style = ParagraphStyle('Title', parent=styles['Title'], fontSize=18, spaceAfter=6, textColor=HexColor('#1a1a2e'))
    heading_style = ParagraphStyle('Heading', parent=styles['Heading2'], fontSize=13, spaceBefore=12, spaceAfter=6, textColor=HexColor('#4361ee'))

    story.append(Paragraph("Model Diff Report", title_style))
    story.append(Paragraph(f"File A: {result.file_a}", styles['Normal']))
    story.append(Paragraph(f"File B: {result.file_b}", styles['Normal']))
    story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
    story.append(Spacer(1, 12))

    # Summary table
    story.append(Paragraph("Summary", heading_style))
    summary_data = [
        ["Metric", "Count"],
        ["Total changes", str(result.total_changes)],
        ["Cells changed", str(result.cells_changed)],
        ["Cells added", str(result.cells_added)],
        ["Cells removed", str(result.cells_removed)],
    ]
    if result.cells_format_changed:
        summary_data.append(["Format changed", str(result.cells_format_changed)])
    t = Table(summary_data, colWidths=[2*inch, 1*inch])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), HexColor('#4361ee')),
        ('TEXTCOLOR', (0, 0), (-1, 0), HexColor('#ffffff')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#dee2e6')),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    story.append(Spacer(1, 12))

    # Changes by sheet
    if result.cell_changes:
        story.append(Paragraph("Changes", heading_style))
        by_sheet: dict[str, list[CellChange]] = {}
        for change in result.cell_changes:
            by_sheet.setdefault(change.sheet, []).append(change)

        for sheet, changes in by_sheet.items():
            story.append(Paragraph(sheet, ParagraphStyle('Sheet', parent=styles['Heading3'], fontSize=11, spaceBefore=8, spaceAfter=4)))
            change_data = [["Cell", "Change", "Old Value", "New Value"]]
            for change in changes[:50]:
                if change.change_type == "changed":
                    change_data.append([change.cell_ref, "Changed", str(change.old_value)[:30], str(change.new_value)[:30]])
                elif change.change_type == "added":
                    change_data.append([change.cell_ref, "Added", "", str(change.new_value)[:30]])
                elif change.change_type == "removed":
                    change_data.append([change.cell_ref, "Removed", str(change.old_value)[:30], ""])
                elif change.change_type == "format_changed":
                    change_data.append([change.cell_ref, "Format", change.old_format or "", change.new_format or ""])
            t = Table(change_data, colWidths=[0.8*inch, 0.8*inch, 2*inch, 2*inch])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), HexColor('#e9ecef')),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#dee2e6')),
                ('TOPPADDING', (0, 0), (-1, -1), 2),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ]))
            story.append(t)
            if len(changes) > 50:
                story.append(Paragraph(f"... and {len(changes) - 50} more changes", styles['Normal']))

    doc.build(story)


def write_report(result: DiffResult, output_path: str, format: str = "console") -> None:
    """Write a diff report to a file or stdout."""
    if format == "console":
        print(generate_console(result))
    elif format == "markdown":
        Path(output_path).write_text(generate_markdown(result), encoding="utf-8")
    elif format == "html":
        Path(output_path).write_text(generate_html(result), encoding="utf-8")
    elif format == "json":
        Path(output_path).write_text(generate_json(result), encoding="utf-8")
    elif format == "pdf":
        generate_pdf(result, output_path)
    else:
        raise ValueError(f"Unknown format: {format}")
