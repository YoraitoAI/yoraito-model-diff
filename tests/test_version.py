"""Slice 7: Version History tests."""

import sys
from pathlib import Path

import pytest
import openpyxl

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.version import (
    VersionHistory, save_version, list_versions, diff_versions,
    Version
)


def _make_model(path, data):
    wb = openpyxl.Workbook()
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    for sheet_name, cells in data.items():
        ws = wb.create_sheet(sheet_name)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return parse_file(path)


def test_save_version(tmp_path):
    """Save a version of a model."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data)

    version = save_version(str(path), message="Initial version", db_path=str(tmp_path / "versions.duckdb"))
    assert version is not None
    assert version.message == "Initial version"
    assert version.file_hash is not None
    assert len(version.version_id) > 0


def test_list_versions(tmp_path):
    """List saved versions."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data)

    save_version(str(path), message="v1", db_path=str(tmp_path / "versions.duckdb"))

    # Modify and save again
    data2 = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    _make_model(path, data2)
    save_version(str(path), message="v2", db_path=str(tmp_path / "versions.duckdb"))

    versions = list_versions(str(path), db_path=str(tmp_path / "versions.duckdb"))
    assert len(versions) == 2


def test_diff_versions(tmp_path):
    """Diff two saved versions."""
    data1 = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data1)
    v1 = save_version(str(path), message="v1", db_path=str(tmp_path / "versions.duckdb"))

    data2 = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    _make_model(path, data2)
    v2 = save_version(str(path), message="v2", db_path=str(tmp_path / "versions.duckdb"))

    result = diff_versions(str(path), v1.version_id, v2.version_id, db_path=str(tmp_path / "versions.duckdb"))
    assert result.total_changes == 1
    assert result.cell_changes[0].old_value == 1000
    assert result.cell_changes[0].new_value == 1200


def test_rollback(tmp_path):
    """Rollback to a previous version."""
    data1 = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data1)
    v1 = save_version(str(path), message="v1", db_path=str(tmp_path / "versions.duckdb"))

    data2 = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    _make_model(path, data2)
    v2 = save_version(str(path), message="v2", db_path=str(tmp_path / "versions.duckdb"))

    # Rollback to v1
    db_path = str(tmp_path / "versions.duckdb")
    vh = VersionHistory(file_path=str(path), db_path=db_path)
    rolled = vh.rollback(v1.version_id, "main")
    vh.close()

    assert rolled is not None
    assert "Rollback" in rolled.message


def test_create_branch(tmp_path):
    """Create a new branch."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data)
    v1 = save_version(str(path), message="v1", db_path=str(tmp_path / "versions.duckdb"))

    db_path = str(tmp_path / "versions.duckdb")
    vh = VersionHistory(file_path=str(path), db_path=db_path)
    vh.create_branch("scenario-a", v1.version_id)
    branches = vh.list_branches()
    vh.close()

    assert "scenario-a" in branches
    assert "main" in branches


def test_duplicate_version_not_created(tmp_path):
    """Saving same content twice doesn't create duplicate."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data)

    v1 = save_version(str(path), message="v1", db_path=str(tmp_path / "versions.duckdb"))
    v2 = save_version(str(path), message="v2", db_path=str(tmp_path / "versions.duckdb"))

    assert v1.version_id == v2.version_id

def test_version_history_loads_cells(tmp_path):
    """Version data can be loaded back as a model."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    path = tmp_path / "model.xlsx"
    _make_model(path, data)
    v1 = save_version(str(path), message="v1", db_path=str(tmp_path / "versions.duckdb"))

    db_path = str(tmp_path / "versions.duckdb")
    vh = VersionHistory(file_path=str(path), db_path=db_path)
    model = vh._load_version_as_model(v1.version_id)
    vh.close()

    assert "Sheet1" in model.sheets
    assert model.sheets["Sheet1"].cells["A1"].value == "Revenue"
    assert model.sheets["Sheet1"].cells["B1"].value == 1000
