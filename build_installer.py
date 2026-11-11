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

import os
import subprocess
import sys


def build():
    """Build the installer using PyInstaller."""
    # Check if PyInstaller is available
    try:
        import PyInstaller
    except ImportError:
        print("PyInstaller not found. Installing...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    # PyInstaller's --add-data separator is ';' on Windows and ':' elsewhere
    static_src = os.path.join("src", "yoraito_model_diff", "web", "static")
    static_dst = os.path.join("yoraito_model_diff", "web", "static")

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "yoraito-model-diff",
        "--onefile",
        "--noconfirm",
        "--paths", "src",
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
        "installer_entry.py",
    ]

    print("Building installer...")
    print("Command:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print("\nBuild complete! Output in dist/")


if __name__ == "__main__":
    build()
