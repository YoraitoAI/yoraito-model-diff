"""Command-line interface for yoraito-model-diff."""

from __future__ import annotations

import argparse
import sys
import os
from pathlib import Path

from yoraito_model_diff import __version__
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
    parser.add_argument("--format", choices=["console", "html", "markdown", "json", "pdf", "excel"],
                        default="console",
                        help="Output format (default: console). 'excel' writes the new file with the changes "
                             "painted in (green added, red removed, amber changed)")
    parser.add_argument("--out", help="Output file path (for html, markdown, json, pdf, excel)")
    parser.add_argument("--formulas", action="store_true", help="Show formula changes")
    parser.add_argument("--impact", action="store_true", help="Show impact analysis")
    parser.add_argument("--shifts", action="store_true", help="Show structural changes (inserted/deleted/moved rows and columns)")
    parser.add_argument("--ai-summary", action="store_true", help="Generate AI summary")
    parser.add_argument("--sheets", nargs=2, metavar=("URL_A", "URL_B"),
                        help="Diff two Google Sheets by URL")
    parser.add_argument("--debug", action="store_true", help="Show full tracebacks and debug logging")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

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

    # Handle review subcommand (before argparse, like the version commands)
    if argv and argv[0] == "review":
        return _review_command(argv[1:])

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
        if args.format == "excel":
            if not args.out:
                print("Error: --out is required for excel format, e.g. --out changes.xlsx")
                sys.exit(1)
            from yoraito_model_diff.redline import write_redline
            stats = write_redline(path_a, path_b, args.out)
            print(f"Highlighted workbook written to {args.out}")
            print(f"  {sum(stats.painted.values())} cells coloured, {stats.listed_only} entries listed on the "
                  f"'Diff summary' sheet only (deleted rows/columns, removed sheets)")
            return
        report = compare_paths(path_a, path_b)

    _emit(report, args)


def _review_command(rest: list[str]) -> None:
    """`review start|list|show|decide|sign|verify|export|import` — the Phase 6 review workflow."""
    import argparse as _ap
    p = _ap.ArgumentParser(prog="yoraito-model-diff review")
    sub = p.add_subparsers(dest="action", required=True)

    p_start = sub.add_parser("start", help="Start a review of the diff of two files")
    p_start.add_argument("file_a")
    p_start.add_argument("file_b")

    sub.add_parser("list", help="List reviews in the store")

    p_show = sub.add_parser("show", help="Show a review: decisions and status")
    p_show.add_argument("review_id")

    p_decide = sub.add_parser("decide", help="Decide on a change or group (by id, e.g. c3 or g1)")
    p_decide.add_argument("review_id")
    p_decide.add_argument("target")
    p_decide.add_argument("choice", choices=["approved", "rejected", "needs_info", "skipped"])
    p_decide.add_argument("--comment", default="")
    p_decide.add_argument("--reviewer", default="user")

    p_sign = sub.add_parser("sign", help="Sign off a review once every item (changed cell, row/column change, sheet change) has a decision")
    p_sign.add_argument("review_id")
    p_sign.add_argument("--reviewer", default="user")

    p_verify = sub.add_parser("verify", help="Check that a signed review has not been altered")
    p_verify.add_argument("review_id")

    p_export = sub.add_parser("export", help="Write a review package (JSON)")
    p_export.add_argument("review_id")
    p_export.add_argument("out")

    p_import = sub.add_parser("import", help="Import a review package (JSON)")
    p_import.add_argument("package")

    a = p.parse_args(rest)

    from yoraito_model_diff.review import ReviewStore

    store = ReviewStore()
    try:
        if a.action == "start":
            from yoraito_model_diff.result import compare_paths
            report = compare_paths(Path(a.file_a), Path(a.file_b))
            review_id = store.start_review(report)
            from yoraito_model_diff.review import save_review_files
            save_review_files(review_id, a.file_a, a.file_b)  # lets the web UI export the highlighted Excel
            print(f"Review started: {review_id}")
            print(f"  {report.files.a.name} vs {report.files.b.name}: {report.summary.total_changes} changes")
        elif a.action == "list":
            rows = store.list_reviews()
            if not rows:
                print("No reviews found.")
                return
            for r in rows:
                print(f"  {r['review_id']}  {r['created_at'][:19]}  {r['status']:<10}  {r['file_a']} vs {r['file_b']}")
        elif a.action == "show":
            report, status = store.get_review(a.review_id)
            print(f"Review {a.review_id}: {status}")
            print(f"  {report.files.a.name} vs {report.files.b.name}")
            for d in (report.review.decisions if report.review else []):
                comment = f" — {d.comment}" if d.comment else ""
                print(f"  {d.target}: {d.choice} ({d.reviewer}){comment}")
        elif a.action == "decide":
            store.decide(a.review_id, a.target, a.choice, a.comment, a.reviewer)
            report, status = store.get_review(a.review_id)
            print(f"{a.target}: {a.choice}. Status: {status}")
        elif a.action == "sign":
            signature = store.sign_off(a.review_id, a.reviewer)
            print(f"Signed off by {a.reviewer}.")
            print(f"  Signature: {signature[:16]}... (HMAC-SHA256; verify with: review verify {a.review_id})")
        elif a.action == "verify":
            ok = store.verify(a.review_id)
            print("PASS: the report and decisions match the signature." if ok
                  else "FAIL: the review does not match its signature — it was altered or is not signed.")
            if not ok:
                sys.exit(1)
        elif a.action == "export":
            path = store.export_package(a.review_id, a.out)
            print(f"Review package written to {path}")
        elif a.action == "import":
            review_id = store.import_package(a.package)
            print(f"Imported review: {review_id}")
    finally:
        store.close()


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
