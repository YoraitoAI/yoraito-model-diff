import { useRef, useState } from "react";
import { api, excelErrorText, openRedline, ReviewListItem } from "../api";
import ComparePanel, { PanelTarget } from "./ComparePanel";

interface Props {
  comparisons: ReviewListItem[] | null;
  refresh: () => void;
}

/** "2026-11-14 12:03:05.123" -> "14 Nov 2026, 12:03" (falls back to the raw text). */
function when(text: string): string {
  const d = new Date(text.replace(" ", "T"));
  return Number.isNaN(d.getTime())
    ? text
    : d.toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export default function StartView({ comparisons, refresh }: Props) {
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [panel, setPanel] = useState<PanelTarget | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const inputA = useRef<HTMLInputElement>(null);
  const inputB = useRef<HTMLInputElement>(null);

  /** Compare, then open the new file in Excel with the changes coloured in. */
  const compare = async () => {
    if (!fileA || !fileB || busy) return;
    setBusy(true);
    setStatus(null);
    try {
      const form = new FormData();
      form.append("file_a", fileA);
      form.append("file_b", fileB);
      const r = await api<{ review_id: string; report: { summary: { total_changes: number } } }>(
        "/api/review/start",
        { method: "POST", body: form },
      );
      refresh();
      const n = r.report.summary.total_changes;
      const found = n === 0 ? "No changes found." : `${n} change${n === 1 ? "" : "s"} found.`;
      try {
        const opened = await openRedline(r.review_id);
        setStatus(
          opened.opened
            ? `${found} Opened in Excel. Use File → Save As there to keep it.`
            : `${found} Excel could not be started automatically. The file is saved at ${opened.path}`,
        );
      } catch (e) {
        setStatus(`${found} ${excelErrorText(e)}`);
      }
    } catch (e) {
      alert("Error: " + (e instanceof Error ? e.message : e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1>Compare two versions</h1>
      <p className="subtitle">
        Pick the earlier version and the new version. Excel opens with the changes coloured in: green added, amber
        changed, red removed.
      </p>
      <div className="file-cards">
        <label className="file-card" onClick={() => inputA.current?.click()}>
          <div className="file-card-head">
            <span className="file-badge before">XLSX</span>
            <span className="file-side-label">BEFORE · EARLIER VERSION</span>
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

      <button className="primary-btn" onClick={compare} disabled={!fileA || !fileB || busy}>
        {busy ? "Comparing…" : "Compare versions"}
      </button>
      {status && <div className="status-line">{status}</div>}

      <h2>Recent comparisons</h2>
      <table className="table">
        <thead>
          <tr>
            <th>WHEN</th>
            <th>FILES</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {(comparisons ?? []).length === 0 && (
            <tr>
              <td colSpan={3} className="empty">
                No comparisons yet.
              </td>
            </tr>
          )}
          {[...(comparisons ?? [])].reverse().map((r) => (
            <tr
              key={r.review_id}
              className="clickable"
              onClick={() => setPanel({ reviewId: r.review_id, nameA: r.file_a, nameB: r.file_b })}
            >
              <td>{when(r.created_at)}</td>
              <td>
                {r.file_a} → {r.file_b}
              </td>
              <td className="row-action">Open</td>
            </tr>
          ))}
        </tbody>
      </table>

      {panel && <ComparePanel key={panel.reviewId} target={panel} onClose={() => setPanel(null)} />}
    </>
  );
}
