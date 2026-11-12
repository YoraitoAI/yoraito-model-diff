import { useEffect, useState } from "react";
import { api, Decision, DiffReport, isGroupDecided, plural, Review } from "../api";

interface Props {
  reviewId: string;
  onBack: () => void;
  onDecision: (reviewId: string, decision: Decision) => void;
}

const DECIDED: Record<Decision["choice"], string> = {
  approved: "Accepted",
  rejected: "Rejected",
  needs_info: "Queried",
  skipped: "Skipped",
};

export default function SignoffView({ reviewId, onBack }: Props) {
  const [report, setReport] = useState<DiffReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reviewer, setReviewer] = useState("user");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ status: string; report: DiffReport }>(`/api/review/${reviewId}`)
      .then((r) => setReport(r.report))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [reviewId]);

  const sign = async () => {
    if (!report || busy) return;
    setBusy(true);
    try {
      const r = await api<{ status: string; report: DiffReport }>(`/api/review/${reviewId}/sign`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reviewer }),
      });
      setReport(r.report);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const verify = async (): Promise<string> => {
    try {
      const r = await api<{ ok: boolean }>(`/api/review/${reviewId}/verify`);
      return r.ok ? "Signature verified: the report and decisions match." : "FAIL: altered after sign-off.";
    } catch (e) {
      return String(e instanceof Error ? e.message : e);
    }
  };

  if (error) return <div className="error-bar">{error}</div>;
  if (!report) return <div className="loading">Loading…</div>;

  const review: Review | null = report.review;
  const decisions = review?.decisions ?? [];
  const changeById = new Map(report.changes.map((c) => [c.id, c]));
  const groupById = new Map(report.groups.map((g) => [g.id, g]));
  const labelFor = (target: string): string => {
    const g = groupById.get(target);
    if (g) return g.change_ids.length > 1 ? `${g.label} (${plural(g.change_ids.length, "change")})` : g.label;
    const c = changeById.get(target);
    return c ? c.cell : target;
  };
  const sheetFor = (target: string): string => groupById.get(target)?.sheet ?? changeById.get(target)?.sheet ?? "—";
  const cellFor = (target: string): string => {
    const c = changeById.get(target);
    if (c) return c.cell;
    const g = groupById.get(target);
    if (g) return g.change_ids.map((id) => changeById.get(id)?.cell).filter(Boolean).slice(0, 3).join(", ") || "—";
    return "—";
  };
  const decidedItems = report.groups.filter((g) => isGroupDecided(g, decisions)).length;
  const allDecided = decidedItems >= report.groups.length;

  return (
    <>
      <div className="review-header">
        <button className="link-btn" onClick={onBack}>
          ← Back to changes
        </button>
        <span className="review-title">Sign off: {report.files.a.name} → {report.files.b.name}</span>
      </div>

      <div className="signoff-grid">
        <div>
          <div className="card">
            <div className="card-title">Review decisions</div>
            <div className="card-sub">
              {decidedItems} of {plural(report.groups.length, "item")} decided (changed cells, inserted or deleted
              rows and columns, and sheet changes)
            </div>
            <table className="table">
              <thead>
                <tr>
                  <th>ITEM</th>
                  <th>SHEET</th>
                  <th>CELLS</th>
                  <th>DECISION</th>
                  <th>COMMENT</th>
                </tr>
              </thead>
              <tbody>
                {decisions.map((d) => (
                  <tr key={d.target}>
                    <td>{labelFor(d.target)}</td>
                    <td>{sheetFor(d.target)}</td>
                    <td>{cellFor(d.target)}</td>
                    <td>
                      <span className={`status-pill ${d.choice}`}>{DECIDED[d.choice]}</span>
                    </td>
                    <td>{d.comment || "—"}</td>
                  </tr>
                ))}
                {decisions.length === 0 && (
                  <tr>
                    <td colSpan={5} className="empty">
                      Nothing decided yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="card">
            <div className="card-title">Sign and export the review record</div>
            <div className="signoff-form">
              <label>
                Reviewer name
                <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
              </label>
            </div>
            <div className="hash-block">
              before {report.files.a.name} sha256 {report.files.a.sha256.slice(0, 12)}
              <br />
              after {report.files.b.name} sha256 {report.files.b.sha256.slice(0, 12)}
              <br />
              engine {report.engine_version} · schema {report.schema_version} · {report.summary.total_changes} changes
            </div>
            {review?.status !== "signed_off" ? (
              <button className="primary-btn" onClick={sign} disabled={busy || !allDecided}>
                {busy ? "Signing…" : "Sign and export"}
              </button>
            ) : (
              <div className="signed-block">
                <div className="signed-note">Signed off by {review.signed_by} at {review.signed_at}.</div>
                <code className="signature">{review.signature?.slice(0, 32)}…</code>
                <button
                  className="secondary-btn"
                  onClick={async () => alert(await verify())}
                >
                  Verify signature
                </button>
              </div>
            )}
            <div className="export-row">
              <a className="secondary-btn" href={`/api/review/${reviewId}/export`}>
                Review package (JSON)
              </a>
            </div>
            <div className="card-sub">
              The package carries the report, every decision, the signed payload and the signature — anyone can confirm it matches these exact files.
            </div>
          </div>
        </div>

        <div className="card side-card">
          <div className="card-title">What signing means</div>
          <p className="side-note">
            Signing records an HMAC-SHA256 over the report and every decision. Later changes to either fail
            <code> review verify</code>, so the exported record stays trustworthy. The key stays on this computer;
            a copy travels inside the exported package so it can be verified elsewhere.
          </p>
          <p className="side-note muted">
            Version history sidebar: reviews are keyed by the uploaded files' hashes, not by a stable file path, so
            saved-version history stays a CLI/store feature for now.
          </p>
        </div>
      </div>
    </>
  );
}
