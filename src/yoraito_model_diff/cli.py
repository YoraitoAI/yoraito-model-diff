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
    parser.add_argument("--shifts", action="store_true", help="Show structural changes (inserted/deleted/moved rows and columns)")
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
            from yoraito_model_diff.version import compare_versions
            from yoraito_model_diff.report import generate_console
            print(generate_console(compare_versions(a.file, a.version_a, a.version_b)))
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

    from yoraito_model_diff.result import compare_models, compare_paths

    if args.sheets:
        from yoraito_model_diff.gsheets import parse_google_sheet_from_env
        url_a, url_b = args.sheets
        report = compare_models(parse_google_sheet_from_env(url_a), parse_google_sheet_from_env(url_b))
    else:
        if args.file_a is None or args.file_b is None:
            print("Error: both file_a and file_b are required")
            sys.exit(1)
        path_a, path_b = Path(args.file_a), Path(args.file_b)
        for path in (path_a, path_b):
            if not path.exists():
                print(f"Error: file not found: {path}")
                sys.exit(1)
        report = compare_paths(path_a, path_b)

    _emit(report, args)


def _emit(report, args) -> None:
    """Render the single result object the way the flags ask (nothing is recomputed here)."""
    from yoraito_model_diff.report import generate_console, write_report

    if args.format == "console":
        print(generate_console(report, show_formulas=args.formulas, show_shifts=args.shifts,
                               show_impact=args.impact))
    elif not args.out:
        print(f"Error: --out is required for {args.format} format")
        sys.exit(1)

    if args.ai_summary:
        from yoraito_model_diff.ai_summary import generate_ai_summary
        print()
        print("AI Summary:")
        print(generate_ai_summary(report))  # provider chosen by yoraito_model_diff.llm

    if args.format != "console":
        write_report(report, args.out, args.format)
        print(f"Report written to {args.out}")


if __name__ == "__main__":
    main()
