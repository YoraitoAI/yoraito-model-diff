import { AssistantStatus } from "../api";
import { SparklesIcon } from "./Icons";

interface Props {
  status: AssistantStatus | null;
  onToggle: () => void;
}

/** The AI assistant on/off switch in the sidebar. Off by default; the provider is chosen in AI settings above it. */
export default function AiSwitch({ status, onToggle }: Props) {
  if (!status) return null;
  const on = status.enabled;
  const title = on ? "AI assistant is on. Click to turn off" : "AI assistant is off. Click to turn on";
  return (
    <div className={"ai-switch-row" + (on ? " on" : "")}>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        className="ai-switch"
        onClick={onToggle}
        title={title}
        aria-label={`AI assistant, ${on ? "on" : "off"}`}
      >
        <span className="nav-icon">
          <SparklesIcon size={19} />
        </span>
        <span className="nav-label ai-label">
          AI assistant
          <small>{on ? (status.local ? "On · this computer" : `On · ${status.label}`) : "Off"}</small>
        </span>
        <span className="toggle-track" aria-hidden="true">
          <span className="toggle-knob" />
        </span>
      </button>
    </div>
  );
}
