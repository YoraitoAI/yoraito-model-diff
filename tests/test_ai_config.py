"""In-app AI settings: saved locally, off by default, key write-only, plain HTTP calls."""

import os
import sys

import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from yoraito_model_diff import ai_config
from yoraito_model_diff.web import app as web_app

client = TestClient(web_app.app)


def test_ai_is_off_by_default():
    status = ai_config.public_status()
    assert status["configured"] is False and status["enabled"] is False
    assert status["provider"] == "off"
    assert "api_key" not in status


def test_settings_are_saved_privately_and_the_key_is_never_returned():
    r = client.post("/api/ai/settings", json={
        "provider": "openai", "model": "gpt-test", "api_key": "sk-secret-value"})
    assert r.status_code == 200
    body = r.json()
    assert body["configured"] is True and body["provider"] == "openai"
    assert "sk-secret-value" not in r.text

    got = client.get("/api/ai/settings")
    assert got.status_code == 200
    assert "sk-secret-value" not in got.text
    assert got.json()["api_key_saved"] is True
    assert got.json()["model"] == "gpt-test"

    status = client.get("/api/ai/status")
    assert "sk-secret-value" not in status.text
    assert status.json()["configured"] is True

    legacy = client.get("/api/llm-status")
    assert "sk-secret-value" not in legacy.text

    path = ai_config.settings_path()
    if os.name == "posix":
        assert (path.stat().st_mode & 0o777) == 0o600


def test_saving_a_model_keeps_the_saved_key_but_clear_or_new_provider_does_not():
    assert client.post("/api/ai/settings", json={
        "provider": "openai", "model": "gpt-a", "api_key": "sk-keep"}).status_code == 200
    kept = client.post("/api/ai/settings", json={"provider": "openai", "model": "gpt-b"})
    assert kept.status_code == 200 and kept.json()["api_key_saved"] is True
    assert "sk-keep" not in kept.text

    cleared = client.post("/api/ai/settings", json={
        "provider": "openai", "model": "gpt-b", "base_url": "http://localhost:11434/v1", "clear_api_key": True})
    assert cleared.status_code == 200 and cleared.json()["configured"] is True
    assert cleared.json()["api_key_saved"] is False

    switched = client.post("/api/ai/settings", json={
        "provider": "anthropic", "model": "claude-test", "api_key": "sk-ant-keep"}).status_code
    assert switched == 200
    other = client.post("/api/ai/settings", json={"provider": "openai", "api_key": "sk-new"})
    assert other.status_code == 200 and other.json()["api_key_saved"] is True
    # switching provider did not reuse the Anthropic key for OpenAI
    assert "sk-new" not in other.text


def test_validation_rules():
    bad = client.post("/api/ai/settings", json={"provider": "wizard"})
    assert bad.status_code == 400
    no_key = client.post("/api/ai/settings", json={"provider": "openai", "model": "gpt-test"})
    assert no_key.status_code == 400 and "API key" in no_key.json()["detail"]
    anth = client.post("/api/ai/settings", json={"provider": "anthropic"})
    assert anth.status_code == 400 and "API key" in anth.json()["detail"]
    bad_url = client.post("/api/ai/settings", json={
        "provider": "openai", "base_url": "not a url", "api_key": "sk-x"})
    assert bad_url.status_code == 400

    ok = client.post("/api/ai/settings", json={
        "provider": "openai", "base_url": "http://localhost:8000/v1"})
    assert ok.status_code == 200 and ok.json()["configured"] is True


def test_ollama_needs_no_key_and_off_stops_ai(monkeypatch):
    saved = client.post("/api/ai/settings", json={"provider": "ollama", "model": "qwen-test"})
    assert saved.status_code == 200 and saved.json()["configured"] is True
    assert saved.json()["api_key_saved"] is False
    from yoraito_model_diff import llm
    assert llm.get_llm_call() is not None

    off = client.post("/api/ai/settings", json={"provider": "off"})
    assert off.status_code == 200 and off.json()["configured"] is False
    assert llm.get_llm_call() is None
    # an explicit saved "off" wins over environment variables (no accidental cloud calls)
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "openai")
    monkeypatch.setenv("YORAITO_AI_API_KEY", "sk-env")
    assert llm.get_llm_call() is None


def test_environment_fallback_still_works_for_cli_and_mcp(monkeypatch, tmp_path):
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", str(tmp_path / "absent.json"))
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "openai")
    monkeypatch.delenv("YORAITO_AI_API_KEY", raising=False)
    monkeypatch.delenv("YORAITO_AI_BASE_URL", raising=False)
    assert ai_config.public_status()["configured"] is False

    monkeypatch.setenv("YORAITO_AI_API_KEY", "sk-cli-secret")
    monkeypatch.setenv("YORAITO_AI_MODEL", "gpt-cli")
    status = ai_config.public_status()
    assert status["configured"] is True and status["provider"] == "openai"
    assert "sk-cli-secret" not in str(status)
    from yoraito_model_diff import llm
    assert llm.get_llm_call() is not None


def test_openai_compatible_call_is_plain_http(monkeypatch):
    from yoraito_model_diff import llm
    seen = {}

    def fake_post(url, body, headers=None):
        seen.update(url=url, body=body, headers=headers)
        return {"choices": [{"message": {"content": "summary text"}}]}

    monkeypatch.setattr(llm, "_post_json", fake_post)
    call = llm._make_openai_call("sk-test", "http://localhost:11434/v1", "qwen-test")
    assert call("system", "user") == "summary text"
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["headers"] == {"Authorization": "Bearer sk-test"}
    assert seen["body"]["model"] == "qwen-test"


def test_anthropic_call_is_plain_http(monkeypatch):
    from yoraito_model_diff import llm
    seen = {}

    def fake_post(url, body, headers=None):
        seen.update(url=url, body=body, headers=headers)
        return {"content": [{"type": "text", "text": "part one "}, {"type": "text", "text": "part two"}]}

    monkeypatch.setattr(llm, "_post_json", fake_post)
    call = llm._make_anthropic_call("sk-ant-test", "claude-test")
    assert call("system", "user") == "part one part two"
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == "sk-ant-test"
