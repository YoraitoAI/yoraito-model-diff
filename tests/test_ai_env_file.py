"""AI set up on the backend: an operator's ``.env`` (or environment) supplies provider, model and key, so users
only switch AI on and ask. The key never reaches the browser, the prompt or the repository.

No test talks to a real provider: the HTTP call is captured.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from xlsx_helpers import make_xlsx

import yoraito_model_diff.llm as llm
from yoraito_model_diff import ai_config, assistant
from yoraito_model_diff.web.app import app

client = TestClient(app, base_url="http://testserver")
KEY = "sk-or-v1-0123456789abcdef0123456789abcdef"
MODEL = "vendor/some-model"  # made up: the app ships no OpenRouter model of its own


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", str(tmp_path / "ai-settings.json"))
    for name in ("YORAITO_ENV_FILE", "YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_MODEL", "YORAITO_AI_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    assistant._enabled = False
    yield
    assistant._enabled = False


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake_post(url, body, headers=None):
        calls.append({"url": url, "headers": headers or {}, "body": body})
        return {"choices": [{"message": {"content": "Revenue went up."}}]}

    monkeypatch.setattr(llm, "_post_json", fake_post)
    return calls


def _env_file(tmp_path, text):
    (tmp_path / ".env").write_text(text, encoding="utf-8")


def _compare(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1000}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1200}})
    with open(a, "rb") as fa, open(b, "rb") as fb:
        res = client.post("/api/review/start", files={"file_a": ("a.xlsx", fa, "application/octet-stream"),
                                                      "file_b": ("b.xlsx", fb, "application/octet-stream")})
    return res.json()["review_id"]


def test_nothing_is_configured_without_an_env_file(tmp_path):
    status = client.get("/api/ai/settings").json()
    assert status["configured"] is False and status["provider"] == "off"


def test_the_openrouter_names_in_the_env_file_set_the_provider_up(tmp_path):
    _env_file(tmp_path, f"OPENROUTER_MODEL={MODEL}\nOPENROUTER_API_KEY={KEY}\n")
    res = client.get("/api/ai/settings")
    status = res.json()
    assert status["configured"] is True and status["provider"] == "openrouter" and status["model"] == MODEL
    assert status["source"] == "environment" and status["api_key_saved"] is True
    assert KEY not in res.text


def test_users_only_switch_on_and_ask_and_the_key_is_sent_only_to_openrouter(tmp_path, sent):
    _env_file(tmp_path, f"OPENROUTER_MODEL={MODEL}\nOPENROUTER_API_KEY={KEY}\n")
    rid = _compare(tmp_path)
    on = client.post("/api/assistant/enabled", json={"enabled": True})  # no AI settings were ever saved
    assert on.status_code == 200 and on.json()["enabled"] is True and on.json()["provider"] == "openrouter"
    assert KEY not in on.text
    res = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "What changed?"}], "review_id": rid})
    assert res.status_code == 200 and KEY not in res.text
    call = sent[0]
    assert call["url"].startswith("https://openrouter.ai/")
    assert call["headers"]["Authorization"] == f"Bearer {KEY}"
    assert call["body"]["model"] == MODEL
    assert KEY not in call["body"]["messages"][0]["content"] + call["body"]["messages"][1]["content"]


def test_the_assistant_stays_off_until_the_user_switches_it_on(tmp_path, sent):
    _env_file(tmp_path, f"OPENROUTER_MODEL={MODEL}\nOPENROUTER_API_KEY={KEY}\n")
    res = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert res.status_code == 409 and sent == []


def test_the_yoraito_names_work_too_and_a_real_environment_variable_wins(tmp_path, monkeypatch):
    _env_file(tmp_path, f"YORAITO_AI_PROVIDER=openrouter\nYORAITO_AI_MODEL=from/file\nYORAITO_AI_API_KEY={KEY}\n")
    assert ai_config.effective_settings()["model"] == "from/file"
    monkeypatch.setenv("YORAITO_AI_MODEL", "from/environment")
    assert ai_config.effective_settings()["model"] == "from/environment"


def test_a_model_is_still_required_for_openrouter(tmp_path):
    _env_file(tmp_path, f"OPENROUTER_API_KEY={KEY}\n")
    cfg = ai_config.effective_settings()
    assert cfg["provider"] == "openrouter" and cfg["configured"] is False


def test_only_the_ai_names_are_read_from_the_env_file(tmp_path):
    _env_file(tmp_path, "OPENAI_API_KEY=sk-should-not-be-used\nANTHROPIC_API_KEY=sk-ant-should-not-be-used\nPATH=/evil\n")
    assert ai_config.effective_settings()["configured"] is False


def test_comments_quotes_and_export_are_understood(tmp_path):
    _env_file(tmp_path, f'# the AI\nexport OPENROUTER_MODEL="{MODEL}"\n\nOPENROUTER_API_KEY=\'{KEY}\'\n')
    cfg = ai_config.effective_settings()
    assert cfg["model"] == MODEL and cfg["api_key"] == KEY


def test_the_env_file_lives_outside_the_source_tree(tmp_path):
    assert ai_config.env_file_path() == tmp_path / ".env"
    assert ai_config.env_file_path().is_relative_to(Path(__file__).resolve().parents[1]) is False


def test_a_user_can_still_choose_their_own_provider(tmp_path):
    _env_file(tmp_path, f"OPENROUTER_MODEL={MODEL}\nOPENROUTER_API_KEY={KEY}\n")
    res = client.post("/api/ai/settings", json={"provider": "off"})
    assert res.status_code == 200 and res.json()["configured"] is False  # their saved choice wins


def test_the_desktop_apps_data_folder_is_where_its_env_file_is_read(tmp_path, monkeypatch):
    """The desktop app clears YORAITO_AI_* and points the database at %LOCALAPPDATA%\\Yoraito; the .env goes beside it."""
    data = tmp_path / "Yoraito"
    data.mkdir()
    monkeypatch.delenv("YORAITO_AI_SETTINGS_FILE", raising=False)
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(data / "reviews.db"))
    (data / ".env").write_text(f"OPENROUTER_MODEL={MODEL}\nOPENROUTER_API_KEY={KEY}\n", encoding="utf-8")
    cfg = ai_config.effective_settings()
    assert cfg["provider"] == "openrouter" and cfg["configured"] is True and cfg["model"] == MODEL
