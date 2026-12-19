import { FormEvent, useEffect, useState } from "react";
import { AiStatus, saveAiSettings } from "../api";
import { SparklesIcon } from "./Icons";

interface Props {
  status: AiStatus | null;
  onClose: () => void;
  onSaved: (status: AiStatus & { saved?: boolean }) => void;
}

/** AI settings: choose a local Ollama model or a cloud provider; the key is stored locally and never shown again. */
export default function AiSettingsDialog({ status, onClose, onSaved }: Props) {
  const [provider, setProvider] = useState(status?.provider || "off");
  const [model, setModel] = useState(status?.model || "");
  const [baseUrl, setBaseUrl] = useState(status?.base_url || "");
  const [apiKey, setApiKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, onClose]);

  const keyWasSaved = Boolean(status?.api_key_saved && status?.provider === provider);
  const needsKeyField = provider === "openai" || provider === "openrouter" || provider === "anthropic";
  const showBaseUrl = provider === "openai" || provider === "ollama";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const saved = await saveAiSettings({
        provider,
        model,
        base_url: provider === "anthropic" || provider === "openrouter" ? "" : baseUrl,
        api_key: apiKey,
      });
      setProvider(saved.provider || "off");
      setModel(saved.model || "");
      setBaseUrl(saved.base_url || "");
      setApiKey("");
      setMessage(
        saved.configured
          ? `AI is on (${saved.active_provider || saved.provider}${saved.model ? ` - ${saved.model}` : ""}).`
          : saved.hint || "AI is off.",
      );
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const currentStatus = message
    ? message
    : status?.configured
      ? `AI is on (${status.active_provider || status.provider}${status.model ? ` - ${status.model}` : ""}).`
      : status?.hint || "AI is off.";

  return (
    <div className="modal-backdrop" onClick={() => !busy && onClose()}>
      <div
        className="modal ai-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ai-dialog-title"
        onClick={(e) => e.stopPropagation()}
      >
        <button className="modal-close" onClick={onClose} aria-label="Close AI settings" disabled={busy}>
          ×
        </button>
        <div className="modal-title" id="ai-dialog-title">
          <span className="ai-title-icon">
            <SparklesIcon size={18} />
          </span>{" "}
          AI settings
        </div>
        <p className="modal-text">
          Choose a model provider for AI summaries and the AI assistant chat. Settings are saved only on this
          computer; the API key is never shown again. AI stays off until you choose a provider.
        </p>

        {status?.source === "environment" && status.configured && (
          <p className="modal-text">
            <strong>AI is already set up for this app</strong> by whoever runs it, so there is nothing to enter. Switch
            AI on in the sidebar and ask. You can still choose your own provider below.
          </p>
        )}

        <form className="ai-form" onSubmit={submit}>
          <label className="form-field">
            Provider
            <select value={provider} onChange={(e) => setProvider(e.target.value)} disabled={busy}>
              <option value="off">Off — no AI calls</option>
              {(status?.providers || []).includes("yoraito") && (
                <option value="yoraito">Yoraito AI — included, no key needed (daily limit)</option>
              )}
              <option value="ollama">Ollama — local model on this computer</option>
              <option value="openai">OpenAI or OpenAI-compatible server</option>
              <option value="openrouter">OpenRouter — one key, many models</option>
              <option value="anthropic">Anthropic (Claude)</option>
            </select>
          </label>

          {showBaseUrl && (
            <label className="form-field">
              Base URL {provider === "ollama" ? "(optional)" : "(optional — for local or compatible servers)"}
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder={provider === "ollama" ? "http://localhost:11434/v1" : "https://api.openai.com/v1"}
                disabled={busy}
              />
            </label>
          )}

          {provider !== "off" && provider !== "yoraito" && (
            <label className="form-field">
              {provider === "openrouter" ? "Model (required)" : "Model (optional)"}
              <input
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={provider === "openrouter" ? "Model name from openrouter.ai/models" : "Default for the provider"}
                required={provider === "openrouter"}
                disabled={busy}
              />
              {provider === "openrouter" && (
                <span className="form-hint">
                  OpenRouter has no default model: copy the name of the one you want from openrouter.ai/models.
                </span>
              )}
              {provider === "ollama" && (
                <span className="form-hint">
                  Leave blank to use the first model installed in Ollama. Local models can be slow on a laptop.
                </span>
              )}
            </label>
          )}

          {needsKeyField && (
            <label className="form-field">
              API key
              <input
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={keyWasSaved ? "Saved — leave blank to keep it" : "Paste API key"}
                disabled={busy}
              />
              {provider === "openai" && (
                <span className="form-hint">
                  Not needed when the base URL points at a server on this computer. Saved locally and never returned
                  by the app.
                </span>
              )}
            </label>
          )}

          <div className="ai-form-foot">
            <button type="submit" className="primary-btn small" disabled={busy}>
              {busy ? "Saving…" : "Save AI settings"}
            </button>
            <button type="button" className="outline-btn" onClick={onClose} disabled={busy}>
              Close
            </button>
          </div>
          <div className={"form-status" + (status?.configured || message ? " on" : "")} role="status">
            {currentStatus}
          </div>
          {error && (
            <div className="form-error" role="alert">
              {error}
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
