"""Build a one-click installer for yoraito-model-diff.

Usage:
    python build_installer.py [--out DIR]

Produces:
    - Windows: dist/yoraito-model-diff.exe
    - macOS: dist/yoraito-model-diff.app (or .dmg)
    - Linux: dist/yoraito-model-diff

Requirements:
    pip install pyinstaller
"""

import argparse
import os
import subprocess
import sys


def build(out: str = "dist"):
    """Build the installer using PyInstaller. The program lands in ``out`` (default ``dist/``)."""
    # Check if PyInstaller is available
    try:
        import PyInstaller
    except ImportError:
        print("PyInstaller not found. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    # PyInstaller's --add-data separator is ';' on Windows and ':' elsewhere
    # Absolute paths: PyInstaller resolves relative ones against the spec folder, not the current folder.
    root = os.path.dirname(os.path.abspath(__file__))
    out = os.path.abspath(out)
    static_src = os.path.join(root, "src", "yoraito_model_diff", "web", "static")
    static_dst = os.path.join("yoraito_model_diff", "web", "static")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "yoraito-model-diff",
        "--onefile",
        "--noconfirm",
        "--distpath", out,
        "--workpath", os.path.join(out, "_build"),
        "--specpath", os.path.join(out, "_build"),
        "--paths", os.path.join(root, "src"),
        "--add-data", f"{static_src}{os.pathsep}{static_dst}",
        "--collect-submodules", "uvicorn",
        "--hidden-import", "yoraito_model_diff.web.app",
        "--hidden-import", "yoraito_model_diff.mcp_server",
        "--hidden-import", "yoraito_model_diff.llm",
        "--hidden-import", "fastapi",
        "--hidden-import", "multipart",
        "--hidden-import", "reportlab",
        "--hidden-import", "mcp",
        "--hidden-import", "duckdb",
        "--hidden-import", "openpyxl",
        # The console window shows the URL and lets the user stop the app, so keep it.
        os.path.join(root, "installer_entry.py"),
    ]

    print("Building installer...")
    print("Command:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print(f"\nBuild complete! Output in {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the one-click installer with PyInstaller.")
    ap.add_argument("--out", default="dist", help="folder for the finished program (default: dist)")
    build(ap.parse_args().out)
