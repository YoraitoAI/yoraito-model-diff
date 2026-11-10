"""LLM client for AI summaries.

Supports multiple providers:
- OpenAI (and any OpenAI-compatible endpoint: Ollama, vLLM, LM Studio, etc.)
- Anthropic
- Auto-detects from environment variables

Environment variables:
- YORAITO_AI_PROVIDER: "openai", "anthropic", "ollama", "auto" (default: auto)
- YORAITO_AI_API_KEY: API key (not needed for Ollama)
- YORAITO_AI_BASE_URL: Base URL for OpenAI-compatible endpoints
- YORAITO_AI_MODEL: Model name (default: gpt-4o-mini / claude-sonnet-4-20250514 / llama3.2)
"""

from __future__ import annotations

import os
from typing import Callable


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
        elif api_key.startswith("sk-"):
            provider = "openai"
        elif base_url and ("ollama" in base_url.lower() or "localhost" in base_url.lower() or "127.0.0.1" in base_url.lower()):
            provider = "openai"  # Ollama is OpenAI-compatible
        elif not api_key and not base_url:
            # Check if Ollama is running locally
            try:
                import urllib.request
                urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2)
                provider = "ollama"
            except Exception:
                return None
        else:
            provider = "openai"

    if provider == "anthropic":
        return _make_anthropic_call(api_key, model or "claude-sonnet-4-20250514")
    elif provider in ("openai", "ollama"):
        if provider == "ollama":
            base_url = base_url or "http://localhost:11434/v1"
            model = model or "llama3.2"
            api_key = api_key or "ollama"  # Ollama doesn't need a real key
        else:
            base_url = base_url or "https://api.openai.com/v1"
            model = model or "gpt-4o-mini"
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

        client = OpenAI(api_key=api_key, base_url=base_url)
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

        client = Anthropic(api_key=api_key)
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
        "configured": False,
    }

    # Check openai
    try:
        import openai
        result["openai"] = True
    except ImportError:
        pass

    # Check anthropic
    try:
        import anthropic
        result["anthropic"] = True
    except ImportError:
        pass

    # Check ollama
    try:
        import urllib.request
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2)
        result["ollama"] = True
    except Exception:
        pass

    # Check if configured
    llm = get_llm_call()
    result["configured"] = llm is not None

    return result
