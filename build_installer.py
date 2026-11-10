"""Build a one-click installer for yoraito-model-diff.

Usage:
    python build_installer.py

Produces:
    - Windows: dist/yoraito-model-diff.exe
    - macOS: dist/yoraito-model-diff.app (or .dmg)
    - Linux: dist/yoraito-model-diff

Requirements:
    pip install pyinstaller
"""

import subprocess
import sys
import os


def build():
    """Build the installer using PyInstaller."""
    # Check if PyInstaller is available
    try:
        import PyInstaller
    except ImportError:
        print("PyInstaller not found. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    # Build command
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "yoraito-model-diff",
        "--onefile",
        "--noconfirm",
        "--add-data", "src/yoraito_model_diff/web/static:yoraito_model_diff/web/static",
        "--hidden-import", "yoraito_model_diff.web.app",
        "--hidden-import", "yoraito_model_diff.mcp_server",
        "--hidden-import", "yoraito_model_diff.llm",
        "--hidden-import", "fastapi",
        "--hidden-import", "uvicorn",
        "--hidden-import", "mcp",
        "--hidden-import", "duckdb",
        "--hidden-import", "openpyxl",
        "--hidden-import", "pandas",
        "--entry-point", "yoraito_model_diff.cli:main",
        "src/yoraito_model_diff/cli.py",
    ]

    # Platform-specific adjustments
    if sys.platform == "darwin":
        cmd.insert(4, "--windowed")  # macOS app bundle
    elif sys.platform == "win32":
        cmd.insert(4, "--noconsole")  # Windows: no console window

    print("Building installer...")
    print("Command:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print("\nBuild complete! Output in dist/")


if __name__ == "__main__":
    build()
