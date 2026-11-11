"""LLM client for AI summaries.

This is the ONLY place that decides which LLM is used (the CLI, web app and MCP
server all go through ``get_llm_call``).

Supports multiple providers:
- OpenAI (and any OpenAI-compatible endpoint: Ollama, vLLM, LM Studio, etc.)
- Anthropic
- Auto-detects from environment variables

Environment variables (nothing else is read, so a stray OPENAI_API_KEY in your
shell can never silently send model data to a cloud provider):
- YORAITO_AI_PROVIDER: "openai", "anthropic", "ollama", "auto" (default: auto)
- YORAITO_AI_API_KEY: API key (not needed for Ollama)
- YORAITO_AI_BASE_URL: Base URL for OpenAI-compatible endpoints
- YORAITO_AI_MODEL: Model name. If unset: gpt-4o-mini (OpenAI) / claude-sonnet-5-5
  (Anthropic) / the first model installed in your local Ollama or OpenAI-compatible server
- YORAITO_AI_TIMEOUT: seconds to wait for a reply (default 120; local models can be slow)
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Callable

OLLAMA_URL = "http://localhost:11434"
LOCAL_HOST_HINTS = ("ollama", "localhost", "127.0.0.1")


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


def list_local_models(base_url: str) -> list[str]:
    """Names of models served at a local Ollama / OpenAI-compatible endpoint ([] if unreachable)."""
    root = base_url.rstrip("/")
    ollama_root = root[:-3] if root.endswith("/v1") else root
    try:  # Ollama's native listing
        return [m["name"] for m in _fetch_json(f"{ollama_root}/api/tags").get("models", [])]
    except Exception:
        pass
    try:  # OpenAI-compatible listing (vLLM, LM Studio, ...)
        return [m["id"] for m in _fetch_json(f"{root}/models").get("data", [])]
    except Exception:
        return []


def _local_model(base_url: str, fallback: str) -> str:
    """First installed model on a local server, so we never ask for one that isn't there."""
    models = list_local_models(base_url)
    return models[0] if models else fallback


def get_llm_call() -> Callable[[str, str], str] | None:
    """Create an LLM call function based on environment variables.

    Returns None if no provider is configured.
    """
    provider = os.environ.get("YORAITO_AI_PROVIDER", "auto").lower()
    api_key = os.environ.get("YORAITO_AI_API_KEY", "")
    base_url = os.environ.get("YORAITO_AI_BASE_URL", "")
    model = os.environ.get("YORAITO_AI_MODEL", "")

    # Auto-detect provider
    if provider == "auto":
        if api_key.startswith("sk-ant-"):
            provider = "anthropic"
        elif base_url and _is_local(base_url):
            provider = "ollama"  # local endpoints are OpenAI-compatible
        elif api_key:
            provider = "openai"
        elif base_url:
            provider = "openai"
        else:
            # Nothing configured: use a local Ollama if one is running
            try:
                _fetch_json(f"{OLLAMA_URL}/api/tags")
                provider = "ollama"
            except Exception:
                return None

    if provider == "anthropic":
        return _make_anthropic_call(api_key, model or "claude-sonnet-5-5")
    elif provider == "ollama":
        base_url = base_url or f"{OLLAMA_URL}/v1"
        model = model or _local_model(base_url, "llama3.2")
        return _make_openai_call(api_key or "ollama", base_url, model)  # Ollama ignores the key
    elif provider == "openai":
        base_url = base_url or "https://api.openai.com/v1"
        if not model:
            model = _local_model(base_url, "gpt-4o-mini") if _is_local(base_url) else "gpt-4o-mini"
        return _make_openai_call(api_key, base_url, model)
    else:
        return None


def _make_openai_call(api_key: str, base_url: str, model: str) -> Callable[[str, str], str]:
    """Create an OpenAI-compatible LLM call."""
    def llm_call(system_prompt: str, user_prompt: str) -> str:
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("openai package required. Install with: pip install openai")

        client = OpenAI(api_key=api_key, base_url=base_url, timeout=_timeout(), max_retries=0)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=2000,
        )
        return response.choices[0].message.content or ""
    return llm_call


def _make_anthropic_call(api_key: str, model: str) -> Callable[[str, str], str]:
    """Create an Anthropic LLM call."""
    def llm_call(system_prompt: str, user_prompt: str) -> str:
        try:
            from anthropic import Anthropic
        except ImportError:
            raise ImportError("anthropic package required. Install with: pip install anthropic")

        client = Anthropic(api_key=api_key, timeout=_timeout(), max_retries=0)
        response = client.messages.create(
            model=model,
            max_tokens=2000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text if response.content else ""
    return llm_call


def check_llm_available() -> dict:
    """Check which LLM providers are available."""
    result = {
        "openai": False,
        "anthropic": False,
        "ollama": False,
        "ollama_models": [],
        "configured": False,
    }

    try:
        import openai  # noqa: F401
        result["openai"] = True
    except ImportError:
        pass

    try:
        import anthropic  # noqa: F401
        result["anthropic"] = True
    except ImportError:
        pass

    models = list_local_models(OLLAMA_URL)
    result["ollama"] = bool(models)
    result["ollama_models"] = models

    result["configured"] = get_llm_call() is not None
    return result
