import { useCallback, useEffect, useState } from "react";
import { api, ReviewListItem } from "./api";
import ActivityView from "./views/ActivityView";
import ComparePage from "./views/ComparePage";
import { ChevronsLeftIcon, ClockIcon, CompareNavIcon, LayersIcon, ShieldIcon } from "./views/Icons";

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

  const refresh = useCallback(() => {
    api<{ reviews: ReviewListItem[] }>("/api/review/list")
      .then((r) => setComparisons(r.reviews))
      .catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(refresh, [refresh]);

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
              <LayersIcon size={26} />
            </span>
            <span className="brand-text">
              <span className="brand-name">Model Diff</span>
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
          <ComparePage refresh={refresh} />
        </div>
        <div hidden={page !== "activity"}>
          <ActivityView comparisons={comparisons} refresh={refresh} />
        </div>
      </main>
    </div>
  );
}
