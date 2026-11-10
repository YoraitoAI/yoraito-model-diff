"""Slice 0: Foundation tests."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")


def test_import_package():
    import yoraito_model_diff
    assert yoraito_model_diff.__version__ == "0.1.0.dev0"


def test_cli_help():
    from yoraito_model_diff.cli import main
    import pytest
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0


def test_cli_missing_files():
    from yoraito_model_diff.cli import main
    import subprocess
    # Should exit with error
    try:
        main(["nonexistent_a.xlsx", "nonexistent_b.xlsx"])
    except SystemExit as e:
        assert e.code == 1


def test_cli_files_loaded(sample_xlsx, tmp_path):
    from yoraito_model_diff.cli import main
    import io
    from contextlib import redirect_stdout
    f = io.StringIO()
    with redirect_stdout(f):
        main([str(sample_xlsx), str(sample_xlsx)])
    output = f.getvalue()
    assert "Files loaded" in output
