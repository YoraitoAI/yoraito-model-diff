"""Command-line interface for yoraito-model-diff."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="yoraito-model-diff",
        description="Diff two Excel/CSV financial models and show what changed.",
    )
    parser.add_argument("file_a", nargs="?", help="First model file (.xlsx, .xls, .csv)")
    parser.add_argument("file_b", nargs="?", help="Second model file (.xlsx, .xls, .csv)")
    parser.add_argument("--format", choices=["console", "html", "markdown", "json", "pdf"],
                        default="console", help="Output format (default: console)")
    parser.add_argument("--out", help="Output file path (for html, markdown, json, pdf)")
    parser.add_argument("--formulas", action="store_true", help="Show formula changes")
    parser.add_argument("--impact", action="store_true", help="Show impact analysis")
    parser.add_argument("--shifts", action="store_true", help="Show shifted reference detection")
    parser.add_argument("--ai-summary", action="store_true", help="Generate AI summary")
    parser.add_argument("--sheets", nargs=2, metavar=("URL_A", "URL_B"),
                        help="Diff two Google Sheets by URL")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0.dev0")

    args = parser.parse_args(argv)

    if args.file_a is None and args.file_b is None and args.sheets is None:
        parser.print_help()
        return

    if args.sheets:
        print(f"Google Sheets diff: {args.sheets[0]} vs {args.sheets[1]}")
        print("Google Sheets support coming in v2. Use Excel files for now.")
        return

    if args.file_a is None or args.file_b is None:
        print("Error: both file_a and file_b are required")
        sys.exit(1)

    path_a = Path(args.file_a)
    path_b = Path(args.file_b)

    if not path_a.exists():
        print(f"Error: file not found: {path_a}")
        sys.exit(1)
    if not path_b.exists():
        print(f"Error: file not found: {path_b}")
        sys.exit(1)

    from .parser import parse_files
    from .diff import diff_models, diff_files

    model_a, model_b = parse_files(path_a, path_b)
    result = diff_models(model_a, model_b)

    print(f"File A: {path_a.name} ({len(model_a.sheets)} sheets, {sum(len(s.cells) for s in model_a.sheets.values())} cells)")
    print(f"File B: {path_b.name} ({len(model_b.sheets)} sheets, {sum(len(s.cells) for s in model_b.sheets.values())} cells)")
    print()

    if result.sheets_added:
        print(f"Sheets added: {', '.join(result.sheets_added)}")
    if result.sheets_removed:
        print(f"Sheets removed: {', '.join(result.sheets_removed)}")
    if result.sheets_unchanged:
        print(f"Sheets unchanged: {', '.join(result.sheets_unchanged)}")
    print()

    print(f"Total changes: {result.total_changes}")
    print(f"  Cells changed: {result.cells_changed}")
    print(f"  Cells added: {result.cells_added}")
    print(f"  Cells removed: {result.cells_removed}")
    if result.cells_format_changed:
        print(f"  Format changed: {result.cells_format_changed}")
    print()

    if args.formulas:
        from .formula import compare_formulas, summarize_formula_change
        print("Formula changes:")
        for change in result.cell_changes:
            if change.old_formula or change.new_formula:
                fc = compare_formulas(change.old_formula, change.new_formula)
                if fc:
                    print(f"  {change.sheet}!{change.cell_ref}: {summarize_formula_change(fc)}")
        print()

    if result.named_ranges_added or result.named_ranges_removed or result.named_ranges_changed:
        print("Named ranges:")
        for name in result.named_ranges_added:
            print(f"  + {name}: {model_b.named_ranges[name].ref}")
        for name in result.named_ranges_removed:
            print(f"  - {name}: {model_a.named_ranges[name].ref}")
        for name, old_ref, new_ref in result.named_ranges_changed:
            print(f"  ~ {name}: {old_ref} -> {new_ref}")
        print()

    if args.shifts and result.shifted:
        from .shifted import summarize_shifts
        print("Shifted references:")
        for s in summarize_shifts(result.shifted):
            print(f"  {s}")
        print()

    if args.impact:
        from .impact import analyze_impact_from_diff
        from .parser import parse_file
        model_b = parse_file(path_b)
        impacts = analyze_impact_from_diff(model_b, result)
        print("Impact analysis:")
        for imp in impacts:
            if imp.impact_count > 0:
                print(f"  {imp.sheet}!{imp.cell_ref}: {imp.impact_count} dependent(s){' (HIGH IMPACT)' if imp.is_high_impact else ''}")
                if imp.impact_chain:
                    for chain in imp.impact_chain[:3]:
                        print(f"    chain: {' -> '.join(chain)}")
        if not any(imp.impact_count > 0 for imp in impacts):
            print("  No downstream dependents found.")
        print()

    if args.ai_summary:
        from .ai_summary import generate_ai_summary, get_llm_call
        llm_call = get_llm_call()
        summary = generate_ai_summary(result, llm_call)
        print("AI Summary:")
        print(summary)
        print()

    if result.cell_changes:
        print("Changes:")
        for change in result.cell_changes[:50]:  # Limit to 50 for console
            if change.change_type == "changed":
                print(f"  {change.sheet}!{change.cell_ref}: {change.old_value!r} -> {change.new_value!r}")
                if change.old_formula or change.new_formula:
                    print(f"    formula: {change.old_formula} -> {change.new_formula}")
            elif change.change_type == "added":
                print(f"  {change.sheet}!{change.cell_ref}: + {change.new_value!r}")
            elif change.change_type == "removed":
                print(f"  {change.sheet}!{change.cell_ref}: - {change.old_value!r}")
            elif change.change_type == "format_changed":
                print(f"  {change.sheet}!{change.cell_ref}: format {change.old_format} -> {change.new_format}")
        if len(result.cell_changes) > 50:
            print(f"  ... and {len(result.cell_changes) - 50} more changes")


if __name__ == "__main__":
    main()
