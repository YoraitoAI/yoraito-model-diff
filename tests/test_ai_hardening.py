"""Phase 8: AI hardening tests.

AI off by default (explicit provider required), cited sentences audited against the
diff, per-session caching of the local-server probe, and the payload preview.
"""

import sys
import time

import pytest

sys.path.insert(0, "src")

from xlsx_helpers import make_xlsx
from yoraito_model_diff.ai_summary import SYSTEM_PROMPT, audit_summary, generate_ai_summary, summary_payload
from yoraito_model_diff.result import compare_paths


@pytest.fixture
def pair(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1000}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1200}})
    return compare_paths(a, b)


def test_ai_off_by_default_even_with_ollama_running(monkeypatch):
    import yoraito_model_diff.llm as llm
    for key in ["YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_BASE_URL", "YORAITO_AI_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(llm, "_fetch_json", lambda url, timeout=2: {"models": [{"name": "qwen3.5:4b"}]})
    assert llm.get_llm_call() is None
    status = llm.check_llm_available()
    assert status["ollama"] is True and status["enabled"] is False


def test_provider_env_enables_ai(monkeypatch):
    import yoraito_model_diff.llm as llm
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "ollama")
    monkeypatch.setattr(llm, "_fetch_json", lambda url, timeout=2: {"models": [{"name": "m1"}]})
    assert llm.get_llm_call() is not None
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "")
    monkeypatch.delenv("YORAITO_AI_MODEL", raising=False)
    monkeypatch.delenv("YORAITO_AI_BASE_URL", raising=False)
    assert llm.get_llm_call() is None  # provider cleared -> off again


def test_system_prompt_requires_citations():
    assert "citation" in SYSTEM_PROMPT
    assert "Never cite a cell that is not in the diff" in SYSTEM_PROMPT


def test_valid_citations_pass_through(pair):
    summary = (
        "- Revenue rose from 1000 to 1200 [Sheet1!B1]\n"
        "- One cell changed on Sheet1 [Sheet1!B1]\n"
    )
    out = audit_summary(pair, summary)
    assert out.splitlines() == summary.splitlines()  # nothing flagged


def test_unknown_citation_is_marked_unverified(pair):
    summary = "- Revenue rose [Sheet1!B2]\n"
    out = audit_summary(pair, summary)
    assert "[unverified]" in out
    assert "Sheet1!B2" not in out.replace("[unverified]", "")


def test_fabricated_number_is_flagged(pair):
    summary = "- Revenue rose by 9999 to 1200 [Sheet1!B1]\n"
    out = audit_summary(pair, summary)
    assert "9999" in out and "not found in the diff" in out


def test_percent_reformatting_is_not_flagged(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Tax", "B1": 0.07}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Tax", "B1": 0.075}})
    report = compare_paths(a, b)
    payload = summary_payload(report)
    assert "0.07" in payload
    out = audit_summary(report, "- Tax rate rose to 7.5% [Sheet1!B1]\n")
    assert "not found" not in out


def test_non_bullet_lines_pass_through(pair):
    summary = "Header line without bullets\n"
    assert audit_summary(pair, summary).splitlines() == summary.splitlines()


def test_generate_ai_summary_audits_mock_llm(pair):
    def mock_llm(system, user):
        return "- Revenue rose from 1000 to 1200 on Sheet1 [Sheet1!B1]\n- Sales collapsed by 9999 [Sheet1!Z9]\n"

    out = generate_ai_summary(pair, mock_llm)
    assert "[Sheet1!B1]" in out
    assert "[unverified]" in out
    assert "9999" in out and "not found in the diff" in out


def test_payload_is_the_exact_prompt(pair):
    payload = summary_payload(pair)
    assert payload.startswith("File A: a.xlsx")
    assert "Total changes: 1" in payload
    assert "Sheet1!B1" not in payload or "B1: 1000 -> 1200" in payload


def test_local_probe_is_cached_per_session(monkeypatch):
    import yoraito_model_diff.llm as llm
    calls = []

    def fake_fetch(url, timeout=2):
        calls.append(url)
        return {"models": [{"name": "m1"}]}

    monkeypatch.setenv("YORAITO_AI_PROBE_TTL", "60")
    monkeypatch.setattr(llm, "_fetch_json", fake_fetch)
    llm._models_cache.clear()
    first = llm.list_local_models("http://localhost:11434")
    second = llm.list_local_models("http://localhost:11434")
    assert first == second == ["m1"]
    assert len(calls) == 1  # served from the cache the second time

    monkeypatch.setenv("YORAITO_AI_PROBE_TTL", "0")
    llm.list_local_models("http://localhost:11434")
    assert len(calls) == 2  # TTL 0 -> always re-probe
    llm._models_cache.clear()
