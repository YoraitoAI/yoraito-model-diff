import { useCallback, useState } from "react";
import { api, Decision, ReviewListItem } from "./api";
import StartView from "./views/StartView";
import ReviewView from "./views/ReviewView";
import SignoffView from "./views/SignoffView";

export type View =
  | { name: "start" }
  | { name: "review"; reviewId: string }
  | { name: "signoff"; reviewId: string };

export default function App() {
  const [view, setView] = useState<View>({ name: "start" });
  const [reviews, setReviews] = useState<ReviewListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshReviews = useCallback(() => {
    api<{ reviews: ReviewListItem[] }>("/api/review/list")
      .then((r) => setReviews(r.reviews))
      .catch((e) => setError(String(e.message || e)));
  }, []);

  const navigate = useCallback(
    (v: View) => {
      setError(null);
      setView(v);
      if (v.name === "start") refreshReviews();
    },
    [refreshReviews],
  );

  const openReview = useCallback((id: string) => navigate({ name: "review", reviewId: id }), [navigate]);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon">▦</span> model-diff
        </div>
        <nav>
          <button
            className={view.name === "start" ? "nav-item active" : "nav-item"}
            onClick={() => navigate({ name: "start" })}
          >
            New review
          </button>
          <button
            className={view.name !== "start" ? "nav-item active" : "nav-item"}
            onClick={() => {
              if (view.name !== "start") openReview(view.reviewId);
            }}
          >
            Reviews
          </button>
        </nav>
        <div className="local-note">
          <span className="dot">●</span> Runs on this computer. Files are not uploaded. AI off.
        </div>
      </aside>
      <main className="content">
        {error && (
          <div className="error-bar" onClick={() => setError(null)}>
            {error} (click to dismiss)
          </div>
        )}
        {view.name === "start" && (
          <StartView
            reviews={reviews}
            refreshReviews={refreshReviews}
            onStarted={(id: string) => navigate({ name: "review", reviewId: id })}
            onOpen={openReview}
          />
        )}
        {view.name === "review" && (
          <ReviewView reviewId={view.reviewId} onSignoff={() => navigate({ name: "signoff", reviewId: view.reviewId })} onBack={() => navigate({ name: "start" })} />
        )}
        {view.name === "signoff" && (
          <SignoffView reviewId={view.reviewId} onBack={() => navigate({ name: "review", reviewId: view.reviewId })} onDecision={(_id: string, _d: Decision) => undefined} />
        )}
      </main>
    </div>
  );
}
