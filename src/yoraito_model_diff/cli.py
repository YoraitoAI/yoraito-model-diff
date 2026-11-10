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

    model_a, model_b = parse_files(path_a, path_b)

    print(f"File A: {path_a.name} ({len(model_a.sheets)} sheets, {sum(len(s.cells) for s in model_a.sheets.values())} cells)")
    print(f"File B: {path_b.name} ({len(model_b.sheets)} sheets, {sum(len(s.cells) for s in model_b.sheets.values())} cells)")
    print()
    for name, sheet in model_a.sheets.items():
        print(f"  Sheet '{name}': {len(sheet.cells)} cells, dims={sheet.dimensions}, hidden={sheet.hidden}")
    print()
    for name, sheet in model_b.sheets.items():
        print(f"  Sheet '{name}': {len(sheet.cells)} cells, dims={sheet.dimensions}, hidden={sheet.hidden}")


if __name__ == "__main__":
    main()
