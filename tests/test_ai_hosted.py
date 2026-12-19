"""The included "Yoraito AI": the app calls the operator's proxy, which holds the OpenRouter key.

The app never holds, saves or returns a key for it. No test talks to a network: the HTTP call is captured.
"""

from __future__ import annotations

import io
import json
import sys
import urllib.error

import pytest

sys.path.insert(0, "src")

import yoraito_model_diff.llm as llm
from yoraito_model_diff import ai_config, assistant

PROXY = "https://ai.example.test/"


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", str(tmp_path / "ai-settings.json"))
    for name in ("YORAITO_ENV_FILE", "YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_MODEL",
                 "YORAITO_AI_BASE_URL", "YORAITO_AI_PROXY_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", "")
    assistant._enabled = False
    yield
    assistant._enabled = False


def test_without_a_proxy_ai_stays_off_by_default():
    cfg = ai_config.effective_settings()
    assert cfg["provider"] == "off" and not cfg["enabled"]


def test_a_built_in_proxy_address_turns_the_included_ai_on_with_no_key(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    cfg = ai_config.effective_settings()
    assert cfg["provider"] == "yoraito" and cfg["enabled"] and cfg["api_key"] == ""
    status = ai_config.public_status()
    assert status["configured"] and status["api_key_saved"] is False and status["hint"] is None


def test_the_proxy_address_can_come_from_the_data_folders_env_file(tmp_path):
    (tmp_path / ".env").write_text(f"YORAITO_AI_PROXY_URL={PROXY}\n", encoding="utf-8")
    assert ai_config.effective_settings()["provider"] == "yoraito"


@pytest.mark.parametrize("url", ["http://ai.example.test/", "ftp://x/", "not a url", "javascript:alert(1)"])
def test_only_https_or_a_local_http_address_is_accepted(monkeypatch, url):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", url)
    assert ai_config.effective_settings()["provider"] == "off"


def test_a_local_http_proxy_is_allowed_for_development(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", "http://127.0.0.1:8787/")
    assert ai_config.effective_settings()["provider"] == "yoraito"


def test_a_user_who_adds_their_own_key_leaves_the_included_ai(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    ai_config.save_settings("openrouter", "vendor/model", api_key="sk-or-v1-own")
    assert ai_config.effective_settings()["provider"] == "openrouter"
    ai_config.save_settings("yoraito")
    cfg = ai_config.effective_settings()
    assert cfg["provider"] == "yoraito" and cfg["api_key"] == ""  # the old key is not used for the hosted service


def test_choosing_off_stays_off_even_when_a_proxy_exists(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    ai_config.save_settings("off")
    assert ai_config.effective_settings()["provider"] == "off"


def test_the_included_ai_cannot_be_chosen_when_the_build_has_none():
    with pytest.raises(ValueError):
        ai_config.save_settings("yoraito")


def test_the_install_id_is_random_stable_and_not_derived_from_the_user(tmp_path):
    first = ai_config.install_id()
    assert len(first) == 32 and ai_config.install_id() == first
    assert (tmp_path / "install-id").read_text() == first


def _capture(monkeypatch, reply=None, error=None):
    seen = {}

    def fake_urlopen(request, timeout=None):
        seen["url"], seen["body"], seen["headers"] = request.full_url, json.loads(request.data), dict(request.header_items())
        if error is not None:
            raise error
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    return seen


def test_a_question_goes_to_the_proxy_without_any_key(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    seen = _capture(monkeypatch, {"reply": "Revenue went up.", "remaining": 19})
    answer = llm.get_llm_call()("rules", "<data>x</data>\n\nUser's question:\nhi")
    assert answer == "Revenue went up."
    assert seen["url"] == PROXY
    assert set(seen["body"]) == {"system", "prompt", "install_id"}
    assert not any(k.lower() in ("authorization", "x-api-key") for k in seen["headers"])


def test_the_proxys_reason_is_shown_when_a_limit_is_reached(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    reason = "You have used today's included AI questions (20 a day)."
    err = urllib.error.HTTPError(PROXY, 429, "Too Many", {}, io.BytesIO(json.dumps({"error": reason}).encode()))
    _capture(monkeypatch, error=err)
    with pytest.raises(llm.LLMError) as caught:
        llm.get_llm_call()("rules", "prompt")
    assert assistant._provider_error(caught.value) == reason


def test_an_unreachable_proxy_gives_a_plain_message(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    _capture(monkeypatch, error=urllib.error.URLError("dns failure"))
    with pytest.raises(llm.LLMError) as caught:
        llm.get_llm_call()("rules", "prompt")
    assert "could not reach" in assistant._provider_error(caught.value).lower()


def test_status_names_yoraito_ai_and_never_a_key(monkeypatch):
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    status = assistant.status()
    assert status["label"] == "Yoraito AI" and status["configured"]
    assert "key" not in json.dumps(status).lower()


def test_no_key_or_proxy_secret_is_in_the_shipped_source():
    import pathlib
    for path in pathlib.Path("src").rglob("*.py"):
        assert "sk-or-v1-" not in path.read_text(encoding="utf-8"), path


def test_the_included_ai_is_listed_only_where_a_proxy_exists(monkeypatch):
    assert "yoraito" not in ai_config.public_status()["providers"]
    monkeypatch.setattr(ai_config, "DEFAULT_PROXY_URL", PROXY)
    assert "yoraito" in ai_config.public_status()["providers"]
