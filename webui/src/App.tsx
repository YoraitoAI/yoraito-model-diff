import { useCallback, useEffect, useState } from "react";
import { AiStatus, api, assistant, AssistantStatus, getAiSettings, ReviewListItem } from "./api";
import ActivityView from "./views/ActivityView";
import AiSettingsDialog from "./views/AiSettingsDialog";
import AiSwitch from "./views/AiSwitch";
import AssistantWidget from "./views/AssistantWidget";
import ComparePage from "./views/ComparePage";
import { BrandMark, Wordmark } from "./views/Brand";
import { ChevronsLeftIcon, ClockIcon, CompareNavIcon, ShieldIcon, SparklesIcon } from "./views/Icons";

type Page = "compare" | "activity";

const COLLAPSE_KEY = "yoraito.sidebarCollapsed";

function loadCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false; // storage can be blocked: the sidebar simply starts open
  }
}

export default function App() {
  const [comparisons, setComparisons] = useState<ReviewListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<Page>("compare");
  const [collapsed, setCollapsed] = useState<boolean>(loadCollapsed);
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);
  const [aiOpen, setAiOpen] = useState(false);
  const [assistantStatus, setAssistantStatus] = useState<AssistantStatus | null>(null);
  // The switch was clicked before a provider was chosen: turn it on once AI settings are saved.
  const [turnOnAfterSave, setTurnOnAfterSave] = useState(false);

  const refresh = useCallback(() => {
    api<{ reviews: ReviewListItem[] }>("/api/review/list")
      .then((r) => setComparisons(r.reviews))
      .catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(refresh, [refresh]);
  useEffect(() => {
    getAiSettings()
      .then(setAiStatus)
      .catch(() => setAiStatus(null));
  }, []);

  const refreshAssistant = useCallback(() => {
    assistant
      .status()
      .then(setAssistantStatus)
      .catch(() => setAssistantStatus(null));
  }, []);
  useEffect(refreshAssistant, [refreshAssistant]);

  const toggleAssistant = async () => {
    if (!assistantStatus) return;
    if (assistantStatus.enabled) {
      setAssistantStatus(await assistant.setEnabled(false));
    } else if (!assistantStatus.configured) {
      setTurnOnAfterSave(true);
      setAiOpen(true);
    } else {
      try {
        setAssistantStatus(await assistant.setEnabled(true));
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    }
  };

  const closeAiSettings = () => {
    setAiOpen(false);
    setTurnOnAfterSave(false);
    refreshAssistant(); // the provider may have changed or been turned off
  };

  const toggleSidebar = () => {
    setCollapsed((was) => {
      try {
        window.localStorage.setItem(COLLAPSE_KEY, was ? "0" : "1");
      } catch {
        /* not remembered, still works */
      }
      return !was;
    });
  };

  const nav = (id: Page, label: string, icon: JSX.Element) => (
    <button
      className={"nav-item" + (page === id ? " active" : "")}
      onClick={() => setPage(id)}
      title={collapsed ? label : undefined}
      aria-label={label}
      aria-current={page === id ? "page" : undefined}
    >
      <span className="nav-icon">{icon}</span>
      <span className="nav-label">{label}</span>
    </button>
  );

  return (
    <div className="shell">
      <aside className={"sidebar" + (collapsed ? " collapsed" : "")}>
        <div className="sidebar-top">
          <div className="brand">
            <span className="brand-logo">
              <BrandMark size={34} />
            </span>
            <span className="brand-text">
              <Wordmark height={20} className="brand-wordmark" />
              <span className="brand-sub">Excel Version Comparator</span>
            </span>
          </div>
          <button
            className="collapse-btn"
            onClick={toggleSidebar}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <span className={collapsed ? "flip" : undefined}>
              <ChevronsLeftIcon size={16} />
            </span>
          </button>
        </div>
        <nav>
          {nav("compare", "Compare", <CompareNavIcon size={19} />)}
          {nav("activity", "Activity Log", <ClockIcon size={19} />)}
          <button
            className={"nav-item" + (aiOpen ? " active" : "")}
            onClick={() => setAiOpen(true)}
            title={collapsed ? "AI settings" : undefined}
            aria-label="AI settings"
            aria-haspopup="dialog"
          >
            <span className="nav-icon">
              <SparklesIcon size={19} />
            </span>
            <span className="nav-label">AI settings</span>
            {!collapsed && (
              <span
                className={"ai-dot" + (aiStatus?.configured ? " on" : "")}
                title={aiStatus?.configured ? "AI is on" : "AI is off"}
              />
            )}
          </button>
          <AiSwitch status={assistantStatus} onToggle={() => void toggleAssistant()} />
        </nav>
        <div className="local-note" title="Local Processing: files stay on this computer">
          <span className="local-icon">
            <ShieldIcon size={26} />
          </span>
          <span className="local-text">
            <strong>Local Processing</strong>
            <span>Files stay on this computer</span>
          </span>
        </div>
      </aside>
      <main className="content">
        {error && (
          <div className="error-bar" onClick={() => setError(null)}>
            {error} (click to dismiss)
          </div>
        )}
        {/* Both pages stay mounted, so a half-finished comparison is still there when you come back. */}
        <div hidden={page !== "compare"}>
          <ComparePage refresh={refresh} aiStatus={aiStatus} onOpenAiSettings={() => setAiOpen(true)} />
        </div>
        <div hidden={page !== "activity"}>
          <ActivityView comparisons={comparisons} refresh={refresh} />
        </div>
      </main>
      {aiOpen && (
        <AiSettingsDialog
          status={aiStatus}
          onClose={closeAiSettings}
          onSaved={(saved) => {
            setAiStatus(saved);
            if (turnOnAfterSave && saved.configured) {
              setTurnOnAfterSave(false);
              assistant
                .setEnabled(true)
                .then(setAssistantStatus)
                .catch(() => refreshAssistant());
            } else {
              refreshAssistant();
            }
          }}
        />
      )}
      {assistantStatus?.enabled && <AssistantWidget status={assistantStatus} comparisons={comparisons} />}
    </div>
  );
}
