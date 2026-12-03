"""Slice 9: Google Sheets support tests."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.gsheets import _parse_csv_content, _extract_sheet_id
from yoraito_model_diff.parser import Model


def test_extract_sheet_id_from_url():
    url = "https://docs.google.com/spreadsheets/d/abc123xyz/edit"
    assert _extract_sheet_id(url) == "abc123xyz"


def test_extract_sheet_id_from_url_with_gid():
    url = "https://docs.google.com/spreadsheets/d/abc123xyz/edit#gid=0"
    assert _extract_sheet_id(url) == "abc123xyz"


def test_extract_sheet_id_raw():
    assert _extract_sheet_id("abc123xyz") == "abc123xyz"


def test_parse_csv_content():
    content = "Revenue,1000\nExpenses,500\nProfit,500"
    model = Model(file_path="test", file_hash="")
    _parse_csv_content(content, "Sheet1", model)
    assert "Sheet1" in model.sheets
    assert model.sheets["Sheet1"].cells["A1"].value == "Revenue"
    assert model.sheets["Sheet1"].cells["B1"].value == 1000
    assert model.sheets["Sheet1"].cells["A2"].value == "Expenses"
    assert model.sheets["Sheet1"].cells["B2"].value == 500


def test_parse_csv_with_empty_cells():
    content = "A,\n,200"
    model = Model(file_path="test", file_hash="")
    _parse_csv_content(content, "Sheet1", model)
    assert model.sheets["Sheet1"].cells["A1"].value == "A"
    assert "B1" not in model.sheets["Sheet1"].cells


def test_parse_csv_numbers():
    content = "1.5,2\n3,4.0"
    model = Model(file_path="test", file_hash="")
    _parse_csv_content(content, "Sheet1", model)
    assert model.sheets["Sheet1"].cells["A1"].value == 1.5
    assert model.sheets["Sheet1"].cells["B1"].value == 2
    assert model.sheets["Sheet1"].cells["A2"].value == 3
    assert model.sheets["Sheet1"].cells["B2"].value == 4.0
