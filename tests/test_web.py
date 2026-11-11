"""Slice 11: Web App tests."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from yoraito_model_diff.web.app import app

client = TestClient(app)


@pytest.fixture
def sample_files(tmp_path):
    import openpyxl
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200, "A2": "Costs", "B2": 500, "A3": "Profit", "B3": 700}}

    def make(path, data):
        wb = openpyxl.Workbook()
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]
        for sn, cells in data.items():
            ws = wb.create_sheet(sn)
            for ref, v in cells.items():
                ws[ref] = v
        wb.save(path)

    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    make(path_a, data_a)
    make(path_b, data_b)
    return path_a, path_b


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_index_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "yoraito-model-diff" in response.text


def test_diff_endpoint(sample_files):
    path_a, path_b = sample_files
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        response = client.post("/api/diff", files={
            "file_a": ("a.xlsx", fa, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "file_b": ("b.xlsx", fb, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        })
    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["total_changes"] == 3
    assert data["summary"]["cells_changed"] == 2
    assert data["summary"]["cells_added"] == 0


def test_export_markdown(sample_files):
    path_a, path_b = sample_files
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        response = client.post("/api/export/markdown", files={
            "file_a": ("a.xlsx", fa, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "file_b": ("b.xlsx", fb, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        })
    assert response.status_code == 200
    data = response.json()
    assert "# Model Diff Report" in data["content"]


def test_export_json(sample_files):
    path_a, path_b = sample_files
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        response = client.post("/api/export/json", files={
            "file_a": ("a.xlsx", fa, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "file_b": ("b.xlsx", fb, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        })
    assert response.status_code == 200
    data = response.json()
    import json
    parsed = json.loads(data["content"])
    assert parsed["summary"]["total_changes"] == 3


def test_export_invalid_format(sample_files):
    path_a, path_b = sample_files
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        response = client.post("/api/export/invalid", files={
            "file_a": ("a.xlsx", fa, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            "file_b": ("b.xlsx", fb, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        })
    assert response.status_code == 400


def test_impact_endpoint(sample_files):
    path_a, path_b = sample_files
    with open(path_b, "rb") as fb:
        response = client.post("/api/impact", data={"sheet": "Sheet1", "cell": "B1"}, files={
            "file_b": ("b.xlsx", fb, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        })
    assert response.status_code == 200
    data = response.json()
    assert "sheet" in data
    assert "cell" in data
