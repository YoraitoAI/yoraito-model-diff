"""AI provider settings saved on this computer.

The downloaded app has no terminal to set environment variables, so the web UI
stores one provider configuration in the app's data folder (next to the review
database). The API key is write-only through the UI: status responses say
whether a key is saved but never return it. AI stays off until a provider is
saved in **AI settings**, or until ``YORAITO_AI_*`` variables are set for
CLI/MCP use.

An operator can also set the provider up **for everyone, on the backend**, so users only switch AI on and ask:
put ``YORAITO_AI_PROVIDER`` / ``YORAITO_AI_MODEL`` / ``YORAITO_AI_API_KEY`` in the server's environment, or in a
``.env`` file in the app's data folder (next to ``ai-settings.json``; ``YORAITO_ENV_FILE`` names another file).
Inside that ``.env`` the names ``OPENROUTER_API_KEY`` and ``OPENROUTER_MODEL`` also work. The key stays on the
server: it is never in the code, never returned by the API, and never sent to the browser.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

PROVIDERS = ("off", "ollama", "openai", "openrouter", "anthropic", "yoraito")

# The hosted "Yoraito AI": the app sends questions to the operator's own proxy (proxy/worker.js), which holds the
# OpenRouter key and enforces the usage limits. The app never holds a key for it. Fill this in once the proxy is
# deployed (a URL is not a secret); ``YORAITO_AI_PROXY_URL`` in the environment or the data folder's ``.env`` wins.
DEFAULT_PROXY_URL = ""
_DEFAULT_BASE = {
    "ollama": "http://localhost:11434/v1",
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "anthropic": "https://api.anthropic.com",
}
# Providers whose address is fixed: the key is only ever sent there, whatever base URL was typed.
_FIXED_BASE = ("anthropic", "openrouter")
# OpenRouter serves hundreds of models, so there is deliberately no default: the user picks one.
_MODEL_REQUIRED = ("openrouter",)
_DEFAULT_MODEL = {
    "ollama": "",
    "openai": "gpt-4o-mini",
    "openrouter": "",
    "anthropic": "claude-sonnet-5-5",
}
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


def is_local_url(url: str) -> bool:
    try:
        host = (urlsplit(url.strip()).hostname or "").lower()
    except ValueError:
        return False
    return host in _LOCAL_HOSTS or host.startswith("127.")


def settings_path() -> Path:
    """Where the saved AI settings live (next to the review database by default)."""
    override = os.environ.get("YORAITO_AI_SETTINGS_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    db = os.environ.get("YORAITO_REVIEW_DB", "").strip()
    if db:
        return Path(db).expanduser().parent / "ai-settings.json"
    return Path.home() / ".yoraito-model-diff" / "ai-settings.json"


def env_file_path() -> Path:
    """The operator's ``.env`` (outside the source tree, so it cannot be committed by accident)."""
    override = os.environ.get("YORAITO_ENV_FILE", "").strip()
    return Path(override).expanduser() if override else settings_path().parent / ".env"


_ENV_FILE_KEYS = ("YORAITO_AI_", "OPENROUTER_")


def _dotenv() -> dict[str, str]:
    """``KEY=VALUE`` lines of the operator's ``.env`` for the AI settings only (other names are ignored)."""
    try:
        text = env_file_path().read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key.startswith(_ENV_FILE_KEYS) and value:
            values[key] = value
    return values


def _env(name: str, file_values: dict[str, str], *aliases: str) -> str:
    """A setting from the real environment, else from the ``.env`` file (the environment wins)."""
    for key in (name, *aliases):
        value = os.environ.get(key, "").strip() if key.startswith("YORAITO_") else ""
        value = value or file_values.get(key, "")
        if value:
            return value
    return ""


def hosted_url(file_values: dict[str, str] | None = None) -> str:
    """The hosted-AI proxy address ("" when none is set). Must be https, or http on this computer for development."""
    url = _env("YORAITO_AI_PROXY_URL", _dotenv() if file_values is None else file_values) or DEFAULT_PROXY_URL
    url = url.strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme == "https" and parts.netloc:
        return url
    if parts.scheme == "http" and is_local_url(url):
        return url
    return ""


def install_id() -> str:
    """A random id for this installation, kept next to the settings. It is not a secret: the proxy only uses it to
    count questions per installation. It says nothing about the user or the computer."""
    path = settings_path().parent / "install-id"
    try:
        value = path.read_text(encoding="utf-8").strip()
        if len(value) == 32 and all(c in "0123456789abcdef" for c in value):
            return value
    except OSError:
        pass
    import uuid
    value = uuid.uuid4().hex
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
    except OSError:
        pass
    return value


def _read_raw() -> dict | None:
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"provider": "off"}
    return data if isinstance(data, dict) else {"provider": "off"}


def _read_saved() -> dict | None:
    raw = _read_raw()
    if raw is None:
        return None
    provider = str(raw.get("provider") or "off").strip().lower()
    if provider == "openai-compatible":
        provider = "openai"
    if provider not in PROVIDERS:
        provider = "off"
    return {
        "provider": provider,
        "model": str(raw.get("model") or "").strip(),
        "base_url": str(raw.get("base_url") or "").strip(),
        "api_key": str(raw.get("api_key") or "").strip(),
    }


def effective_settings() -> dict:
    """The provider configuration in force: saved AI settings first, else ``YORAITO_AI_*`` environment."""
    saved = _read_saved()
    file_values = _dotenv()
    if saved is not None:
        provider = saved["provider"]
        if provider == "off":
            return {"provider": "off", "model": "", "base_url": "", "api_key": "",
                    "configured": False, "enabled": False, "local": False, "source": "saved"}
        api_key = saved["api_key"] or _env("YORAITO_AI_API_KEY", file_values, "OPENROUTER_API_KEY")
        model = saved["model"]
        base_url = saved["base_url"]
        source = "saved"
    else:
        provider = _env("YORAITO_AI_PROVIDER", file_values).lower()
        api_key = _env("YORAITO_AI_API_KEY", file_values, "OPENROUTER_API_KEY")
        base_url = _env("YORAITO_AI_BASE_URL", file_values)
        model = _env("YORAITO_AI_MODEL", file_values, "OPENROUTER_MODEL")
        source = "environment"
        if not provider and file_values.get("OPENROUTER_API_KEY") and not os.environ.get("YORAITO_AI_API_KEY"):
            provider = "openrouter"  # the operator's .env names OpenRouter's variables: that is the provider
        if provider == "openai-compatible":
            provider = "openai"
        if not provider:
            if api_key.startswith("sk-ant-"):
                provider = "anthropic"
            elif api_key or base_url:
                provider = "openai"
            elif hosted_url(file_values):
                provider = "yoraito"  # nothing else configured: the included, limited AI
            else:
                return {"provider": "off", "model": "", "base_url": "", "api_key": "",
                        "configured": False, "enabled": False, "local": False, "source": "off"}

    if provider == "yoraito":
        proxy = hosted_url(file_values)
        if not proxy:
            return {"provider": "off", "model": "", "base_url": "", "api_key": "",
                    "configured": False, "enabled": False, "local": False, "source": source}
        return {"provider": "yoraito", "model": "", "base_url": proxy, "api_key": "",
                "configured": True, "enabled": True, "local": is_local_url(proxy), "source": "hosted"}

    if provider in ("off", "none") or provider not in _DEFAULT_BASE:
        return {"provider": "off", "model": "", "base_url": "", "api_key": "",
                "configured": False, "enabled": False, "local": False, "source": source}

    resolved_base = base_url or _DEFAULT_BASE[provider]
    if provider in _FIXED_BASE:
        resolved_base = _DEFAULT_BASE[provider]  # the provider's own endpoint is fixed
    local = provider not in _FIXED_BASE and is_local_url(resolved_base)
    needs_key = provider in _FIXED_BASE or (provider == "openai" and not local)
    configured = bool(api_key) if needs_key else True
    if provider in _MODEL_REQUIRED and not model:
        configured = False
    return {
        "provider": provider,
        "model": model,
        "base_url": resolved_base,
        "api_key": api_key or ("local" if provider == "openai" and local else ""),
        "configured": configured,
        "enabled": configured,
        "local": local,
        "source": source,
    }


def public_status() -> dict:
    cfg = effective_settings()
    provider = cfg["provider"]
    described_model = cfg["model"] or (_DEFAULT_MODEL.get(provider, "") if provider != "off" else "")
    if provider == "off":
        hint = "AI is off. Open AI settings to choose a provider."
    elif provider in _MODEL_REQUIRED and not cfg["model"]:
        hint = f"{provider} needs a model name. Open AI settings to choose one."
    elif not cfg["configured"]:
        hint = f"{provider} needs an API key. Open AI settings to add it."
    else:
        hint = None
    return {
        "configured": cfg["configured"],
        "enabled": cfg["enabled"],
        "provider": provider if provider != "off" else "off",
        "active_provider": None if provider == "off" else provider,
        "model": described_model if provider != "off" else "",
        "base_url": cfg["base_url"] if provider in ("openai", "ollama") else "",
        "local": cfg["local"],
        "api_key_saved": bool(cfg["api_key"] and cfg["api_key"] not in ("local", "ollama")),
        "saved": _read_saved() is not None,
        "source": cfg["source"],
        "hint": hint,
        "providers": [p for p in PROVIDERS if p != "yoraito" or hosted_url()],  # the included AI only where a proxy exists
    }


def save_settings(provider: str, model: str = "", base_url: str = "", api_key: str = "",
                  clear_api_key: bool = False) -> dict:
    """Validate and store the selected provider for this computer. Raises ValueError for an unusable choice."""
    provider = (provider or "off").strip().lower()
    if provider == "openai-compatible":
        provider = "openai"
    if provider not in PROVIDERS:
        raise ValueError("Provider must be off, ollama, openai, openrouter, anthropic or yoraito.")
    if provider == "off":
        _write({"provider": "off"})
        return public_status()
    if provider == "yoraito":
        if not hosted_url():
            raise ValueError("The included Yoraito AI is not available in this build. Choose another provider.")
        _write({"provider": "yoraito", "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        return public_status()

    model = (model or "").strip()
    base_url = (base_url or "").strip()
    if base_url:
        parts = urlsplit(base_url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("Base URL must start with http:// or https:// and include a host.")
    if provider in _FIXED_BASE:
        base_url = ""  # the provider's endpoint is fixed; the key is the only credential
    resolved_base = base_url or _DEFAULT_BASE[provider]
    existing = _read_saved() or {}
    if clear_api_key:
        key = ""
    elif (api_key or "").strip():
        key = api_key.strip()
    elif existing.get("provider") == provider:
        key = existing.get("api_key", "")
    else:
        key = ""
    if provider == "ollama":
        key = ""
    if provider == "openai" and not key and not is_local_url(resolved_base):
        raise ValueError("OpenAI needs an API key unless the base URL is on this computer.")
    if provider == "anthropic" and not key:
        raise ValueError("Anthropic needs an API key.")
    if provider == "openrouter" and not key:
        raise ValueError("OpenRouter needs an API key.")
    if provider in _MODEL_REQUIRED and not model:
        raise ValueError("OpenRouter needs a model name: choose one from openrouter.ai/models.")
    _write({"provider": provider, "model": model, "base_url": base_url, "api_key": key,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return public_status()


def _write(payload: dict) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
