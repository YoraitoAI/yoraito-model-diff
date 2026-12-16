"""Slice 5: AI Summary tests."""

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models, DiffResult
from yoraito_model_diff.result import compare_models
from yoraito_model_diff.ai_summary import (
    build_diff_summary, generate_ai_summary, _basic_summary
)
from yoraito_model_diff.llm import get_llm_call


TMP = Path(tempfile.gettempdir())  # not "/tmp": the suite also runs on Windows


def _make_model(path, data):
    import openpyxl
    wb = openpyxl.Workbook()
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    for sheet_name, cells in data.items():
        ws = wb.create_sheet(sheet_name)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return parse_file(path)


def test_build_diff_summary():
    """Build diff summary text."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    path_a = TMP / "test_ai_a.xlsx"
    path_b = TMP / "test_ai_b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = compare_models(model_a, model_b)
    summary = build_diff_summary(result)
    assert "File A:" in summary
    assert "File B:" in summary
    assert "Total changes: 1" in summary
    assert "B1" in summary


def test_generate_ai_summary_no_changes():
    """Generate summary for no changes."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path_a = TMP / "test_ai_c.xlsx"
    path_b = TMP / "test_ai_d.xlsx"
    model_a = _make_model(path_a, data)
    model_b = _make_model(path_b, data)
    result = compare_models(model_a, model_b)
    summary = generate_ai_summary(result, None)
    assert "No changes detected" in summary


def test_generate_ai_summary_basic():
    """Generate basic summary without LLM."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200, "A2": "Expenses", "B2": 500}}
    path_a = TMP / "test_ai_e.xlsx"
    path_b = TMP / "test_ai_f.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = compare_models(model_a, model_b)
    summary = generate_ai_summary(result, None)
    assert "Total changes:" in summary
    assert "cells changed" in summary
    assert "cells added" in summary


def test_basic_summary():
    """Test _basic_summary function."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    path_a = TMP / "test_ai_g.xlsx"
    path_b = TMP / "test_ai_h.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = compare_models(model_a, model_b)
    summary = _basic_summary(result)
    assert "Total changes: 1" in summary
    assert "1 cells changed" in summary


def test_generate_ai_summary_with_mock_llm():
    """Generate summary with mock LLM."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    path_a = TMP / "test_ai_i.xlsx"
    path_b = TMP / "test_ai_j.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = compare_models(model_a, model_b)

    def mock_llm(system, user):
        return "Revenue increased from 1000 to 1200."

    summary = generate_ai_summary(result, mock_llm)
    assert "Revenue increased from 1000 to 1200." in summary


def test_generate_ai_summary_llm_failure():
    """Handle LLM failure gracefully."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    path_a = TMP / "test_ai_k.xlsx"
    path_b = TMP / "test_ai_l.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = compare_models(model_a, model_b)

    def failing_llm(system, user):
        raise Exception("API error")

    summary = generate_ai_summary(result, failing_llm)
    assert "AI summary failed" in summary
    assert "Total changes:" in summary


def test_get_llm_call_none_when_nothing_configured(monkeypatch):
    """No YORAITO_AI_* settings -> no LLM, even if a local Ollama is running (AI is off by default)."""
    import yoraito_model_diff.llm as llm
    for key in ["YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_BASE_URL", "YORAITO_AI_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(llm, "_fetch_json", lambda url, timeout=2: {"models": [{"name": "qwen3.5:4b"}]})
    assert get_llm_call() is None


def test_legacy_env_vars_are_ignored(monkeypatch):
    """OPENAI_API_KEY alone must NOT enable an LLM (it would silently send data to a cloud provider)."""
    import yoraito_model_diff.llm as llm
    for key in ["YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_BASE_URL", "YORAITO_AI_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-be-ignored")
    monkeypatch.setattr(llm, "_fetch_json", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    assert get_llm_call() is None


def test_ollama_uses_installed_model_not_a_hardcoded_one(monkeypatch):
    """Regression: the app asked Ollama for 'llama3.2' even when only another model was installed."""
    import yoraito_model_diff.llm as llm
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "ollama")
    for key in ["YORAITO_AI_API_KEY", "YORAITO_AI_BASE_URL", "YORAITO_AI_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(llm, "_fetch_json", lambda url, timeout=2: {"models": [{"name": "qwen3.5:4b"}]})

    captured = {}
    monkeypatch.setattr(llm, "_make_openai_call", lambda key, base, model: captured.update(model=model, base=base) or (lambda s, u: ""))
    assert get_llm_call() is not None
    assert captured["model"] == "qwen3.5:4b"
    assert captured["base"] == "http://localhost:11434/v1"


def test_explicit_model_wins_over_autodetect(monkeypatch):
    import yoraito_model_diff.llm as llm
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "ollama")
    monkeypatch.setenv("YORAITO_AI_MODEL", "my-model")
    monkeypatch.setattr(llm, "_fetch_json", lambda url, timeout=2: {"models": [{"name": "other"}]})
    captured = {}
    monkeypatch.setattr(llm, "_make_openai_call", lambda key, base, model: captured.update(model=model) or (lambda s, u: ""))
    get_llm_call()
    assert captured["model"] == "my-model"
