"""Slice 8: MCP Integration tests."""

import sys
import json
import asyncio
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.mcp_server import mcp


@pytest.fixture
def sample_files(tmp_path):
    import openpyxl
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200, "A2": "Costs", "B2": 500, "A3": "Profit", "B3": 700}}

    def make(path, data):
        wb = openpyxl.Workbook()
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]
        for sheet_name, cells in data.items():
            ws = wb.create_sheet(sheet_name)
            for ref, value in cells.items():
                ws[ref] = value
        wb.save(path)

    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    make(path_a, data_a)
    make(path_b, data_b)
    return str(path_a), str(path_b)


@pytest.mark.asyncio
async def test_list_tools():
    tools = await mcp.list_tools()
    names = [t.name for t in tools]
    assert "modeldiff_compare" in names
    assert "modeldiff_compare_folder" in names
    assert "modeldiff_summary" in names
    assert "modeldiff_impact" in names
    assert "modeldiff_export" in names
    assert "modeldiff_version" in names
    assert "modeldiff_rollback" in names
    assert len(names) == 8


@pytest.mark.asyncio
async def test_compare(sample_files):
    path_a, path_b = sample_files
    result = await mcp.call_tool("modeldiff_compare", {"file_a": path_a, "file_b": path_b})
    text = result.content[0].text
    data = json.loads(text)
    assert data["summary"]["total_changes"] == 3
    assert data["summary"]["cells_changed"] == 2
    assert data["summary"]["cells_added"] == 0


@pytest.mark.asyncio
async def test_summary(sample_files):
    path_a, path_b = sample_files
    result = await mcp.call_tool("modeldiff_summary", {"file_a": path_a, "file_b": path_b})
    text = result.content[0].text
    assert "Total changes: 3" in text
    assert "Cells changed: 2" in text


@pytest.mark.asyncio
async def test_summary_with_ai(sample_files):
    path_a, path_b = sample_files
    result = await mcp.call_tool("modeldiff_summary", {"file_a": path_a, "file_b": path_b, "ai": False})
    text = result.content[0].text
    assert "Total changes: 3" in text


@pytest.mark.asyncio
async def test_export_markdown(sample_files, tmp_path):
    path_a, path_b = sample_files
    result = await mcp.call_tool("modeldiff_export", {
        "file_a": path_a, "file_b": path_b, "format": "markdown"
    })
    text = result.content[0].text
    assert "# Model Diff Report" in text


@pytest.mark.asyncio
async def test_export_to_file(sample_files, tmp_path):
    path_a, path_b = sample_files
    out = str(tmp_path / "report.md")
    result = await mcp.call_tool("modeldiff_export", {
        "file_a": path_a, "file_b": path_b, "format": "markdown", "output_path": out
    })
    text = result.content[0].text
    assert "Report written to" in text
    assert Path(out).exists()


@pytest.mark.asyncio
async def test_version_and_rollback(sample_files, tmp_path):
    path_a, path_b = sample_files
    # Save version
    result = await mcp.call_tool("modeldiff_version", {
        "file_path": path_a, "message": "v1"
    })
    text = result.content[0].text
    data = json.loads(text)
    assert "version_id" in data
    v1_id = data["version_id"]

    # Save another version
    result2 = await mcp.call_tool("modeldiff_version", {
        "file_path": path_b, "message": "v2"
    })
    data2 = json.loads(result2.content[0].text)
    v2_id = data2["version_id"]

    # Rollback
    result3 = await mcp.call_tool("modeldiff_rollback", {
        "file_path": path_a, "version_id": v1_id
    })
    text3 = result3.content[0].text
    data3 = json.loads(text3)
    assert data3["rolled_back_to"] == v1_id
    assert "new_version_id" in data3


@pytest.mark.asyncio
async def test_compare_folder_uses_the_two_files(sample_files, tmp_path):
    path_a, path_b = sample_files
    folder = tmp_path / "pair"
    folder.mkdir()
    for source, name in ((path_a, "before.xlsx"), (path_b, "after.xlsx")):
        (folder / name).write_bytes(Path(source).read_bytes())
    result = await mcp.call_tool("modeldiff_compare_folder", {"folder": str(folder)})
    data = json.loads(result.content[0].text)
    assert data["summary"]["total_changes"] == 3
