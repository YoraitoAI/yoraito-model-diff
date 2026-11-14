import { useCallback, useEffect, useState } from "react";
import { api, ReviewListItem } from "./api";
import StartView from "./views/StartView";

export default function App() {
  const [comparisons, setComparisons] = useState<ReviewListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api<{ reviews: ReviewListItem[] }>("/api/review/list")
      .then((r) => setComparisons(r.reviews))
      .catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(refresh, [refresh]);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon">▦</span> model-diff
        </div>
        <nav>
          <button className="nav-item active">Compare</button>
        </nav>
        <div className="local-note">
          <span className="dot">●</span> Runs on this computer. Files are not uploaded.
        </div>
      </aside>
      <main className="content">
        {error && (
          <div className="error-bar" onClick={() => setError(null)}>
            {error} (click to dismiss)
          </div>
        )}
        <StartView comparisons={comparisons} refresh={refresh} />
      </main>
    </div>
  );
}
