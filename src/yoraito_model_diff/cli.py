"""Command-line interface for yoraito-model-diff."""

from __future__ import annotations

import argparse
import sys
import os
from pathlib import Path

from yoraito_model_diff.errors import ModelDiffError, internal_error_message, new_reference
from yoraito_model_diff.log import configure_logging, get_logger

log = get_logger("cli")


def main(argv: list[str] | None = None) -> None:
    """Entry point. Expected problems print a safe message; unexpected ones print a ref id
    (details in the log). ``--debug`` re-raises with the full traceback."""
    if argv is None:
        argv = sys.argv[1:]
    debug = "--debug" in argv
    argv = [a for a in argv if a != "--debug"]
    configure_logging(debug)
    try:
        _run(argv)
    except ModelDiffError as e:
        print(f"Error: {e.message}", file=sys.stderr)
        sys.exit(1)
    except Exception:
        if debug:
            raise
        ref = new_reference()
        log.error("internal_error ref=%s", ref, exc_info=True)
        print(f"Error: {internal_error_message(ref)}", file=sys.stderr)
        sys.exit(1)


def _run(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="yoraito-model-diff",
        description="Diff two Excel/CSV financial models and show what changed.",
    )
    parser.add_argument("file_a", nargs="?", help="First model file (.xlsx, .csv)")
    parser.add_argument("file_b", nargs="?", help="Second model file (.xlsx, .csv)")
    parser.add_argument("--format", choices=["console", "html", "markdown", "json", "pdf"],
                        default="console", help="Output format (default: console)")
    parser.add_argument("--out", help="Output file path (for html, markdown, json, pdf)")
    parser.add_argument("--formulas", action="store_true", help="Show formula changes")
    parser.add_argument("--impact", action="store_true", help="Show impact analysis")
    parser.add_argument("--shifts", action="store_true", help="Show shifted reference detection")
    parser.add_argument("--ai-summary", action="store_true", help="Generate AI summary")
    parser.add_argument("--sheets", nargs=2, metavar=("URL_A", "URL_B"),
                        help="Diff two Google Sheets by URL")
    parser.add_argument("--debug", action="store_true", help="Show full tracebacks and debug logging")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0.dev0")

    # Handle version subcommands manually (before argparse)
    version_cmds = {"save", "history", "vdiff", "rollback", "branch"}
    if argv and argv[0] in version_cmds:
        cmd = argv[0]
        rest = argv[1:]
        if cmd == "save":
            import argparse as _ap
            p = _ap.ArgumentParser(prog="yoraito-model-diff save")
            p.add_argument("file")
            p.add_argument("--message", "-m", default="")
            p.add_argument("--author", default="user")
            p.add_argument("--branch", default="main")
            a = p.parse_args(rest)
            from yoraito_model_diff.version import save_version
            version = save_version(a.file, a.message, a.author, branch=a.branch)
            print(f"Saved version: {version.version_id}")
            print(f"  File: {version.file_path}")
            print(f"  Hash: {version.file_hash[:12]}...")
            print(f"  Message: {version.message}")
            print(f"  Branch: {version.branch}")
            return
        elif cmd == "history":
            import argparse as _ap
            p = _ap.ArgumentParser(prog="yoraito-model-diff history")
            p.add_argument("file")
            p.add_argument("--branch", default=None)
            p.add_argument("--limit", type=int, default=20)
            a = p.parse_args(rest)
            from yoraito_model_diff.version import list_versions
            versions = list_versions(a.file, branch=a.branch)
            if not versions:
                print("No versions found.")
                return
            print(f"Version history for {a.file}:")
            print()
            for v in versions[:a.limit]:
                print(f"  {v.version_id}  {str(v.created_at)[:19]}  {v.author}  [{v.branch}]")
                if v.message:
                    print(f"    {v.message}")
                print()
            return
        elif cmd == "vdiff":
            import argparse as _ap
            p = _ap.ArgumentParser(prog="yoraito-model-diff vdiff")
            p.add_argument("file")
            p.add_argument("version_a")
            p.add_argument("version_b")
            a = p.parse_args(rest)
            from yoraito_model_diff.version import diff_versions
            result = diff_versions(a.file, a.version_a, a.version_b)
            from yoraito_model_diff.report import generate_console
            print(generate_console(result))
            return
        elif cmd == "rollback":
            import argparse as _ap
            p = _ap.ArgumentParser(prog="yoraito-model-diff rollback")
            p.add_argument("file")
            p.add_argument("version_id")
            p.add_argument("--branch", default="main")
            a = p.parse_args(rest)
            from yoraito_model_diff.version import VersionHistory, default_db_path
            db_path = default_db_path(a.file)
            vh = VersionHistory(file_path=a.file, db_path=db_path)
            version = vh.rollback(a.version_id, a.branch)
            vh.close()
            print(f"Rolled back to {a.version_id}")
            print(f"New version: {version.version_id}")
            print("Note: version history was updated. The file on disk was NOT changed.")
            return
        elif cmd == "branch":
            import argparse as _ap
            p = _ap.ArgumentParser(prog="yoraito-model-diff branch")
            p.add_argument("file")
            p.add_argument("branch_name")
            p.add_argument("--from-version", default=None)
            a = p.parse_args(rest)
            from yoraito_model_diff.version import VersionHistory, default_db_path
            db_path = default_db_path(a.file)
            vh = VersionHistory(file_path=a.file, db_path=db_path)
            vh.create_branch(a.branch_name, a.from_version)
            vh.close()
            print(f"Created branch: {a.branch_name}")
            return

    # Handle web subcommand
    if argv and argv[0] == "web":
        try:
            from .web.app import main as web_main
        except (ImportError, SystemError):
            from yoraito_model_diff.web.app import main as web_main
        # Parse remaining args for --port
        rest = argv[1:]
        port = None
        if "--port" in rest:
            idx = rest.index("--port")
            if idx + 1 >= len(rest) or not rest[idx + 1].isdigit():
                print("Error: --port needs a number, e.g. --port 9000")
                sys.exit(1)
            port = rest[idx + 1]
            os.environ["YORAITO_PORT"] = port
        web_main()
        return

    args = parser.parse_args(argv)

    if args.file_a is None and args.file_b is None and args.sheets is None:
        parser.print_help()
        return

    # Handle Google Sheets diff
    if args.sheets:
        from yoraito_model_diff.gsheets import parse_google_sheet_from_env
        url_a, url_b = args.sheets
        model_a = parse_google_sheet_from_env(url_a)
        model_b = parse_google_sheet_from_env(url_b)
        from yoraito_model_diff.diff import diff_models
        result = diff_models(model_a, model_b)
        from yoraito_model_diff.report import write_report
        if args.format == "console":
            write_report(result, None, "console")
        else:
            if not args.out:
                print(f"Error: --out is required for {args.format} format")
                return
            write_report(result, args.out, args.format)
            print(f"Report written to {args.out}")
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

    from yoraito_model_diff.parser import parse_files
    from yoraito_model_diff.diff import diff_models, diff_files

    model_a, model_b = parse_files(path_a, path_b)
    result = diff_models(model_a, model_b)

    print(f"File A: {path_a.name} ({len(model_a.sheets)} sheets, {sum(len(s.cells) for s in model_a.sheets.values())} cells)")
    print(f"File B: {path_b.name} ({len(model_b.sheets)} sheets, {sum(len(s.cells) for s in model_b.sheets.values())} cells)")
    print()

    if result.sheets_added:
        print(f"Sheets added: {', '.join(result.sheets_added)}")
    if result.sheets_removed:
        print(f"Sheets removed: {', '.join(result.sheets_removed)}")
    if result.sheets_renamed:
        print("Sheets renamed: " + ", ".join(f"{o} -> {n}" for o, n in result.sheets_renamed))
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
        from yoraito_model_diff.formula import compare_formulas, summarize_formula_change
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
        from yoraito_model_diff.shifted import summarize_shifts
        print("Shifted references:")
        for s in summarize_shifts(result.shifted):
            print(f"  {s}")
        print()

    if args.impact:
        from yoraito_model_diff.impact import analyze_impact_from_diff
        from yoraito_model_diff.parser import parse_file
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
        from yoraito_model_diff.ai_summary import generate_ai_summary
        summary = generate_ai_summary(result)  # provider chosen by yoraito_model_diff.llm
        print("AI Summary:")
        print(summary)
        print()

    from yoraito_model_diff.report import write_report

    if args.format == "console":
        write_report(result, None, "console")
    else:
        if not args.out:
            print(f"Error: --out is required for {args.format} format")
            sys.exit(1)
        write_report(result, args.out, args.format)
        print(f"Report written to {args.out}")



if __name__ == "__main__":
    main()
