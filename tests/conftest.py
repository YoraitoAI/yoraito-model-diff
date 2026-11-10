import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8")) if (FIXTURES / name).exists() else {}


@pytest.fixture
def sample_xlsx(tmp_path):
    """Create a simple Excel file for testing."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A1"] = "Revenue"
    ws["B1"] = 1000
    ws["A2"] = "Expenses"
    ws["B2"] = 500
    ws["A3"] = "Net Income"
    ws["B3"] = "=B1-B2"
    path = tmp_path / "sample.xlsx"
    wb.save(path)
    return path


@pytest.fixture
def sample_csv(tmp_path):
    """Create a simple CSV file for testing."""
    path = tmp_path / "sample.csv"
    path.write_text("Revenue,1000\nExpenses,500\nNet Income,=B1-B2\n")
    return path
