"""LLM client for AI summaries.

This is the ONLY place that decides which LLM is used (the CLI, web app and MCP
server all go through ``get_llm_call``).

**AI is off by default.** A provider is enabled either by the in-app **AI
settings** (saved in ``ai-settings.json`` next to the review database) or by
setting ``YORAITO_AI_*`` variables before starting the CLI/MCP server. A
running Ollama is never picked up silently.

Providers: local Ollama, OpenAI (and OpenAI-compatible: Ollama, vLLM, LM Studio),
OpenRouter (you choose the model; there is no default), Anthropic. Calls use plain HTTP (``urllib``), so the downloaded app needs no
extra SDK packages for any provider.

Environment variables (used when no settings are saved):
- YORAITO_AI_PROVIDER: "openai", "openrouter", "anthropic", "ollama" — enables AI
- YORAITO_AI_API_KEY: API key (not needed for Ollama)
- YORAITO_AI_BASE_URL: Base URL for OpenAI-compatible endpoints
- YORAITO_AI_MODEL: Model name (required for OpenRouter). If unset: gpt-4o-mini (OpenAI) / claude-sonnet-5-5
  (Anthropic) / the first model installed in your local Ollama or OpenAI-compatible server
- YORAITO_AI_TIMEOUT: seconds to wait for a reply (default 120; local models can be slow)
- YORAITO_AI_PROBE_TTL: seconds a local-server listing stays cached (default 300)

Only ``YORAITO_AI_*`` variables are read; ``OPENAI_API_KEY`` /
``ANTHROPIC_API_KEY`` are deliberately ignored, so a key in your shell can never
silently send model data to a cloud provider.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Callable
from urllib.parse import urlsplit

from . import ai_config

OLLAMA_URL = "http://localhost:11434"
LOCAL_HOST_HINTS = ("ollama", "localhost", "127.0.0.1")

# OpenRouter asks apps to identify themselves; these say what the app is, nothing about the user.
OPENROUTER_HEADERS = {"HTTP-Referer": "https://github.com/YoraitoAI/yoraito-model-diff", "X-Title": "Yoraito Model Diff"}

# Per-session cache of local-server model listings, so the UI and repeated AI
# requests do not re-probe a local server on every call.
_models_cache: dict[str, tuple[float, list[str]]] = {}


class LLMError(RuntimeError):
    """A provider request failed; ``status_code`` is the HTTP status when there was one."""

    def __init__(self, message: str, status_code: int | None = None, safe_message: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.safe_message = safe_message  # a reason written by our own proxy, fit to show the user as it is


def _probe_ttl() -> float:
    try:
        return float(os.environ.get("YORAITO_AI_PROBE_TTL", "300"))
    except ValueError:
        return 300.0


def _timeout() -> float:
    try:
        return float(os.environ.get("YORAITO_AI_TIMEOUT", "120"))
    except ValueError:
        return 120.0


def _is_local(base_url: str) -> bool:
    return any(hint in base_url.lower() for hint in LOCAL_HOST_HINTS)


def _fetch_json(url: str, timeout: float = 2):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read())


def _post_json(url: str, body: dict, headers: dict | None = None) -> dict:
    """A small JSON POST over plain HTTP, with a safe error message when the provider refuses."""
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise LLMError(f"the AI provider returned HTTP {error.code}", status_code=error.code) from None
    except TimeoutError:
        raise LLMError("the AI request timed out") from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise LLMError("the AI request timed out") from None
        raise LLMError("could not reach the AI endpoint") from None


def list_local_models(base_url: str) -> list[str]:
    """Names of models served at a local Ollama / OpenAI-compatible endpoint ([] if unreachable).

    Results are cached per session (``YORAITO_AI_PROBE_TTL``, default 300 s) so a slow
    or absent local server is probed at most once per TTL window.
    """
    now = time.monotonic()
    cached = _models_cache.get(base_url)
    if cached and now - cached[0] < _probe_ttl():
        return cached[1]
    root = base_url.rstrip("/")
    ollama_root = root[:-3] if root.endswith("/v1") else root
    models: list[str] = []
    try:  # Ollama's native listing
        models = [m["name"] for m in _fetch_json(f"{ollama_root}/api/tags").get("models", [])]
    except Exception:
        try:  # OpenAI-compatible listing (vLLM, LM Studio, ...)
            models = [m["id"] for m in _fetch_json(f"{root}/models").get("data", [])]
        except Exception:
            models = []
    _models_cache[base_url] = (now, models)
    return models


def _local_model(base_url: str, fallback: str) -> str:
    """First installed model on a local server, so we never ask for one that isn't there."""
    models = list_local_models(base_url)
    return models[0] if models else fallback


def get_llm_call() -> Callable[[str, str], str] | None:
    """Create an LLM call function from the saved AI settings or environment variables.

    Returns None unless the user explicitly configured a provider (AI is off by
    default: no saved provider, no LLM — even if a local Ollama is running).
    """
    cfg = ai_config.effective_settings()
    if not cfg["enabled"]:
        return None
    provider = cfg["provider"]
    api_key = cfg["api_key"]
    base_url = cfg["base_url"]
    model = cfg["model"]

    if provider == "anthropic":
        return _make_anthropic_call(api_key, model or "claude-sonnet-5-5", base_url or "https://api.anthropic.com")
    if provider == "ollama":
        base_url = base_url or f"{OLLAMA_URL}/v1"
        model = model or _local_model(base_url, "llama3.2")
        return _make_openai_call(api_key or "ollama", base_url, model)  # Ollama ignores the key
    if provider == "yoraito":
        return _make_hosted_call(base_url)
    if provider == "openrouter":
        return _make_openai_call(api_key, base_url or "https://openrouter.ai/api/v1", model, OPENROUTER_HEADERS)
    if provider == "openai":
        base_url = base_url or "https://api.openai.com/v1"
        if not model:
            model = _local_model(base_url, "gpt-4o-mini") if _is_local(base_url) else "gpt-4o-mini"
        return _make_openai_call(api_key, base_url, model)
    return None


def _chat_completions_url(base_url: str) -> str:
    root = base_url.rstrip("/")
    if root.endswith("/v1"):
        return root + "/chat/completions"
    if not urlsplit(root).path.strip("/"):
        return root + "/v1/chat/completions"
    return root + "/chat/completions"


def _make_openai_call(api_key: str, base_url: str, model: str,
                      extra_headers: dict | None = None) -> Callable[[str, str], str]:
    """Create an OpenAI-compatible LLM call over plain HTTP (no SDK package needed)."""
    url = _chat_completions_url(base_url)
    headers = {**(extra_headers or {}), **({"Authorization": f"Bearer {api_key}"} if api_key else {})}

    def llm_call(system_prompt: str, user_prompt: str) -> str:
        reply = _post_json(url, {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.3,
            "max_tokens": 2000,
        }, headers)
        choices = reply.get("choices") or [{}]
        message = choices[0].get("message") or {}
        return message.get("content") or ""
    return llm_call


def _make_hosted_call(proxy_url: str) -> Callable[[str, str], str]:
    """The included Yoraito AI: the proxy holds the key, picks the model and counts questions per installation.

    Nothing secret is sent or kept here. When the proxy refuses (a daily limit, say) its reason is a plain sentence
    that we show as it is, since we wrote it.
    """
    def llm_call(system_prompt: str, user_prompt: str) -> str:
        body = json.dumps({"system": system_prompt, "prompt": user_prompt, "install_id": ai_config.install_id()}).encode("utf-8")
        request = urllib.request.Request(proxy_url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=_timeout()) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            reason = None
            try:
                reason = str(json.loads(error.read().decode("utf-8")).get("error") or "")[:240] or None
            except Exception:
                pass
            raise LLMError(f"the AI service returned HTTP {error.code}", status_code=error.code, safe_message=reason) from None
        except TimeoutError:
            raise LLMError("the AI request timed out") from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise LLMError("the AI request timed out") from None
            raise LLMError("could not reach the AI endpoint") from None
        except ValueError:
            raise LLMError("the AI service sent an unreadable answer") from None
        return str(data.get("reply") or "")
    return llm_call


def _make_anthropic_call(api_key: str, model: str, base_url: str = "https://api.anthropic.com") -> Callable[[str, str], str]:
    """Create an Anthropic Messages API call over plain HTTP (no SDK package needed)."""
    root = (base_url or "https://api.anthropic.com").rstrip("/")
    url = root + ("/messages" if root.endswith("/v1") else "/v1/messages")

    def llm_call(system_prompt: str, user_prompt: str) -> str:
        reply = _post_json(url, {
            "model": model,
            "max_tokens": 2000,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }, {"x-api-key": api_key, "anthropic-version": "2023-06-01"})
        return "".join(block.get("text", "") for block in reply.get("content", []) if block.get("type") == "text")
    return llm_call


def check_llm_available() -> dict:
    """Check which LLM providers are available and whether one is configured (never returns keys)."""
    cfg = ai_config.effective_settings()
    models = list_local_models(OLLAMA_URL)
    return {
        "openai": True,
        "anthropic": True,
        "ollama": bool(models),
        "ollama_models": models,
        "configured": cfg["configured"],
        "enabled": cfg["enabled"],
        "provider": None if cfg["provider"] == "off" else cfg["provider"],
        "model": cfg["model"] or ("" if cfg["provider"] in ("off", "ollama") else {
            "openai": "gpt-4o-mini", "anthropic": "claude-sonnet-5-5"}.get(cfg["provider"], "")),
        "local": cfg["local"],
    }
