import { useRef, useState } from "react";
import { api, ReviewListItem } from "../api";

interface Props {
  reviews: ReviewListItem[] | null;
  refreshReviews: () => void;
  onStarted: (reviewId: string) => void;
  onOpen: (reviewId: string) => void;
}

export default function StartView({ reviews, refreshReviews, onStarted, onOpen }: Props) {
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const inputA = useRef<HTMLInputElement>(null);
  const inputB = useRef<HTMLInputElement>(null);

  const compare = async () => {
    if (!fileA || !fileB || busy) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file_a", fileA);
      form.append("file_b", fileB);
      const r = await api<{ review_id: string; report: { summary: { total_changes: number } } }>(
        "/api/review/start",
        { method: "POST", body: form },
      );
      refreshReviews();
      onStarted(r.review_id);
    } catch (e) {
      alert("Error: " + (e instanceof Error ? e.message : e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1>Start a review</h1>
      <p className="subtitle">
        Pick the version you approved and the new version. We show what changed, what it affects, and give you a
        report to sign.
      </p>
      <div className="file-cards">
        <label className="file-card" onClick={() => inputA.current?.click()}>
          <div className="file-card-head">
            <span className="file-badge before">XLSX</span>
            <span className="file-side-label">BEFORE · APPROVED VERSION</span>
            <span className="replace-btn">Replace</span>
          </div>
          <div className="file-name">{fileA ? fileA.name : "Choose a file…"}</div>
          <div className="file-meta">{fileA ? `${(fileA.size / 1024).toFixed(0)} KB` : "click to browse"}</div>
        </label>
        <input
          ref={inputA}
          type="file"
          accept=".xlsx,.xls,.csv"
          style={{ display: "none" }}
          onChange={(e) => setFileA(e.target.files?.[0] ?? null)}
        />
        <label className="file-card" onClick={() => inputB.current?.click()}>
          <div className="file-card-head">
            <span className="file-badge after">XLSX</span>
            <span className="file-side-label">AFTER · NEW VERSION</span>
            <span className="replace-btn">Replace</span>
          </div>
          <div className="file-name">{fileB ? fileB.name : "Choose a file…"}</div>
          <div className="file-meta">{fileB ? `${(fileB.size / 1024).toFixed(0)} KB` : "click to browse"}</div>
        </label>
        <input
          ref={inputB}
          type="file"
          accept=".xlsx,.xls,.csv"
          style={{ display: "none" }}
          onChange={(e) => setFileB(e.target.files?.[0] ?? null)}
        />
      </div>

      <div className="card options-card">
        <div className="options-title">What should we watch?</div>
        <div className="options-sub">Every change is ranked by how much it moves the model.</div>
        <label className="checkbox-row">
          <input type="checkbox" checked disabled readOnly /> Align inserted rows and columns — report a new row once,
          not every cell below it <span className="option-note">Always on</span>
        </label>
        <label className="checkbox-row muted">
          <input type="checkbox" disabled readOnly /> Include formatting · Fonts, fills and number formats{" "}
          <span className="option-note">Coming soon</span>
        </label>
        <label className="checkbox-row muted">
          <input type="checkbox" disabled readOnly /> AI explanation · Off. Uses your own key; shows what is sent first{" "}
          <span className="option-note">Set on the server with YORAITO_AI_PROVIDER</span>
        </label>
      </div>

      <button className="primary-btn" onClick={compare} disabled={!fileA || !fileB || busy}>
        {busy ? "Comparing…" : "Compare versions"}
      </button>

      <h2>Recent reviews</h2>
      <table className="table">
        <thead>
          <tr>
            <th>MODEL</th>
            <th>FILES</th>
            <th>STATUS</th>
            <th>REVIEW ID</th>
          </tr>
        </thead>
        <tbody>
          {(reviews ?? []).length === 0 && (
            <tr>
              <td colSpan={4} className="empty">
                No reviews yet.
              </td>
            </tr>
          )}
          {(reviews ?? []).map((r) => (
            <tr key={r.review_id} onClick={() => onOpen(r.review_id)} className="clickable">
              <td>{r.file_a}</td>
              <td>
                {r.file_a} → {r.file_b}
              </td>
              <td>
                <span className={`status-pill ${r.status}`}>{r.status.replace("_", " ")}</span>
              </td>
              <td>{r.review_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
