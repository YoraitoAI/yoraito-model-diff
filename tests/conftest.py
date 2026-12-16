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


@pytest.fixture(autouse=True)
def _isolate_from_real_llm(monkeypatch, tmp_path):
    """Tests must behave the same on every machine: never pick up a developer's
    YORAITO_AI_* settings, saved ai-settings.json or a locally running Ollama."""
    import sys
    sys.path.insert(0, "src")
    import yoraito_model_diff.llm as llm

    for key in ["YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_BASE_URL",
                "YORAITO_AI_MODEL", "YORAITO_AI_TIMEOUT"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", str(tmp_path / "ai-settings.json"))
    llm._models_cache.clear()

    def _no_network(*args, **kwargs):
        raise OSError("network disabled in tests")
    monkeypatch.setattr(llm, "_fetch_json", _no_network)
