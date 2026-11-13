import { useEffect, useMemo, useState } from "react";
import { api, Change, ChangeGroup, Decision, DiffReport, isGroupDecided, plural, PreviewCell } from "../api";

interface Props {
  reviewId: string;
  onSignoff: () => void;
  onBack: () => void;
}

const DECIDED: Record<Decision["choice"], string> = {
  approved: "Accepted",
  rejected: "Rejected",
  needs_info: "Queried",
  skipped: "Skipped",
};

function changeById(report: DiffReport): Map<string, Change> {
  return new Map(report.changes.map((c) => [c.id, c]));
}

function eventFor(report: DiffReport, g: ChangeGroup) {
  return g.event != null ? report.structure[g.event] : null;
}

export default function ReviewView({ reviewId, onSignoff, onBack }: Props) {
  const [report, setReport] = useState<DiffReport | null>(null);
  const [status, setStatus] = useState<string>("open");
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [aiStatus, setAiStatus] = useState<LlmStatus | null>(null);

  useEffect(() => {
    api<LlmStatus>("/api/llm-status").then(setAiStatus).catch(() => setAiStatus(null));
  }, []);

  useEffect(() => {
    api<{ status: string; report: DiffReport }>(`/api/review/${reviewId}`)
      .then((r) => {
        setReport(r.report);
        setStatus(r.status);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [reviewId]);

  const byId = useMemo(() => (report ? changeById(report) : new Map<string, Change>()), [report]);
  const groups = report?.groups ?? [];

  useEffect(() => {
    if (groups.length && selected == null) setSelected(groups[0].id);
  }, [groups, selected]);

  const decisions = report?.review?.decisions ?? [];
  const decisionFor = (groupId: string): Decision | null => {
    const direct = decisions.find((d) => d.target === groupId);
    if (direct) return direct;
    const g = groups.find((x) => x.id === groupId);
    if (!g) return null;
    const viaMember = g.change_ids
      .map((cid) => decisions.find((d) => d.target === cid))
      .find(Boolean) as Decision | undefined;
    return viaMember ?? null;
  };

  const decidedCount = groups.filter((g) => isGroupDecided(g, decisions)).length;

  const submitDecision = async (choice: Decision["choice"]) => {
    if (!report || !selected || busy) return;
    setBusy(true);
    try {
      const r = await api<{ status: string; report: DiffReport }>(`/api/review/${reviewId}/decide`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target: selected, choice, comment, reviewer: "user" }),
      });
      setReport(r.report);
      setStatus(r.status);
      setComment("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const remaining = groups.length - decidedCount;
  const signed = status === "signed_off" || report?.review?.status === "signed_off";

  /** One click for the items nobody has decided yet. Items already marked Query or Reject are left alone. */
  const acceptRemaining = async () => {
    if (!report || busy || remaining === 0) return;
    const ok = window.confirm(
      `Accept the ${plural(remaining, "item")} you have not decided yet?

` +
        "Items you already marked Query or Reject keep their decision. " +
        "In the signed report each of these is recorded as \"Accepted in bulk\".",
    );
    if (!ok) return;
    setBusy(true);
    try {
      const r = await api<{ decided: number; status: string; report: DiffReport }>(
        `/api/review/${reviewId}/decide-remaining`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ choice: "approved", reviewer: "user" }),
        },
      );
      setReport(r.report);
      setStatus(r.status);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (error) return <div className="error-bar">{error}</div>;
  if (!report) return <div className="loading">Loading…</div>;

  const selectedGroup = groups.find((g) => g.id === selected) ?? null;
  const selDecision = selected ? decisionFor(selected) : null;
  const selMembers = selectedGroup ? selectedGroup.change_ids.map((id) => byId.get(id)!).filter(Boolean) : [];
  const selEvent = selectedGroup ? eventFor(report, selectedGroup) : null;
  const selImpact = selectedGroup
    ? report.impact.filter((i) => selMembers.some((m) => m.sheet === i.sheet && m.cell === i.cell))
    : [];

  return (
    <>
      <div className="review-header">
        <button className="link-btn" onClick={onBack}>
          ← Reviews
        </button>
        <span className="review-title">
          {report.files.a.name} → {report.files.b.name}
        </span>
        <span className="hashes">
          {report.files.a.sha256.slice(0, 8)} → {report.files.b.sha256.slice(0, 8)}
        </span>
        <span className="spacer" />
        <span className="reviewed-count">
          Reviewed {decidedCount} of {groups.length} items
        </span>
        <button
          className="secondary-btn small"
          onClick={acceptRemaining}
          disabled={busy || signed || remaining === 0}
          title="Accept every item you have not decided yet. Items already marked Query or Reject are kept."
        >
          Accept all remaining{remaining > 0 ? ` (${remaining})` : ""}
        </button>
        <button className="primary-btn small" onClick={onSignoff} disabled={decidedCount < groups.length}>
          Go to sign-off
        </button>
      </div>

      <div className="stat-cards">
        <div className="stat-card">
          <div className="stat-label">Changes found</div>
          <div className="stat-value">{report.summary.total_changes}</div>
          <div className="stat-sub">
            {plural(report.changes.length, "cell")} · {plural(report.structure.length, "row/column change")} ·{" "}
            {plural(groups.filter((g) => g.kind === "sheet").length, "sheet change")}
          </div>
        </div>
        <div className="stat-card">
          <div className="stat-label">High impact</div>
          <div className="stat-value">{report.summary.high_impact}</div>
          <div className="stat-sub">changed cells that 10 or more cells depend on</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Checks raised</div>
          <div className="stat-value">{report.summary.checks_failed}</div>
          <div className="stat-sub">{report.checks[0]?.message ?? "none"}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Status</div>
          <div className="stat-value small">{status.replace("_", " ")}</div>
          <div className="stat-sub">{report.warnings[0] ?? "no warnings"}</div>
        </div>
      </div>

      {report.headers.length > 0 && (
        <div className="header-note">
          Columns matched by header row:{" "}
          {report.headers
            .map((h) => `${h.sheet} (before: ${h.row_a ? `row ${h.row_a}` : "none found"}, after: ${h.row_b ? `row ${h.row_b}` : "none found"})`)
            .join(" · ")}
        </div>
      )}

      <div className="review-body">
        <div className="group-list">
          <div className="list-toolbar">
            <span className="chip active">Ranked by impact</span>
          </div>
          {groups.map((g, i) => {
            const d = decisionFor(g.id);
            const members = g.change_ids.map((id) => byId.get(id)!).filter(Boolean);
            const ev = eventFor(report, g);
            return (
              <div
                key={g.id}
                className={g.id === selected ? "group-row selected" : "group-row"}
                onClick={() => setSelected(g.id)}
              >
                <div className="group-rank">{i + 1}</div>
                <div className="group-main">
                  <div className="group-title">
                    {g.kind !== "sheet" && <span className="sheet-tag">{g.sheet}</span>}
                    <span>{g.label}</span>
                    {g.sheet_change && <span className="badge row_added">sheet {g.sheet_change}</span>}
                    {members[0]?.reason && <span className={`badge ${members[0].reason}`}>{badgeText(members[0].reason)}</span>}
                    {ev && <span className="badge row_added">{ev.kind.replace("_", " ")}</span>}
                    {members.some((m) => report.checks.length > 0 && m.severity === "high") && (
                      <span className="badge check">Check</span>
                    )}
                  </div>
                  <div className="group-sub">
                    {g.kind === "sheet"
                      ? sheetSummary(g)
                      : ev
                        ? `${ev.sheet}: ${plural(ev.count, ev.kind.split("_")[0])} at ${ev.index}` +
                          (ev.preview.length ? ` · e.g. ${previewText(ev.preview[0])}` : "")
                        : members
                            .slice(0, 3)
                            .map((m) => `${m.sheet}.${m.cell}: ${shown(m.old_value, m.old_formula)} → ${shown(m.new_value, m.new_formula)}`)
                            .join(" · ")}
                  </div>
                  <div className="group-reach">
                    {g.kind === "sheet"
                      ? "Whole-sheet change"
                      : ev
                        ? `${plural(ev.affected_cells, "cell")} affected`
                        : members.length > 1
                          ? `${members.length} changes`
                          : members[0]?.impact_count
                            ? `Feeds ${plural(members[0].impact_count, "cell")} in file B`
                            : "Not referenced by any total"}
                  </div>
                </div>
                <div className={`group-status ${d ? d.choice : "open"}`}>{d ? DECIDED[d.choice] : "Open"}</div>
              </div>
            );
          })}
        </div>

        <div className="detail-panel">
          <div className="detail-head">
            {selectedGroup && <>CHANGE {groups.findIndex((g) => g.id === selected) + 1} OF {groups.length}</>}
          </div>
          <div className="detail-title">{selectedGroup?.label ?? "Nothing selected"}</div>
          {selMembers.length > 0 && (
            <div className="ba-table">
              {selMembers.map((m) => (
                <div className="ba-row" key={m.id}>
                  <span className="ba-cell">{m.sheet}.{m.cell}</span>
                  <span className="ba-old">{fmt(m.old_value)} {m.old_formula ? ` ${m.old_formula}` : ""}</span>
                  <span className="ba-arrow">→</span>
                  <span className="ba-new">{fmt(m.new_value)} {m.new_formula ? ` ${m.new_formula}` : ""}</span>
                </div>
              ))}
            </div>
          )}
          {selectedGroup?.kind === "sheet" && (
            <div className="ba-table">
              <div className="ba-row">
                <span className="ba-cell">{selectedGroup.sheet}</span>
                <span className="ba-old">{sheetSummary(selectedGroup)}</span>
              </div>
              {selectedGroup.preview.slice(0, 8).map((p, i) => (
                <div className="ba-row" key={i}>
                  <span className="ba-cell" />
                  <span className="ba-old">{previewText(p)}</span>
                </div>
              ))}
            </div>
          )}
          {selEvent && (
            <div className="ba-table">
              <div className="ba-row">
                <span className="ba-cell">{selEvent.sheet}</span>
                <span className="ba-old">{selEvent.kind.replace("_", " ")} at {selEvent.index}</span>
                <span className="ba-arrow">→</span>
                <span className="ba-new">{selEvent.count} line(s), {selEvent.affected_cells} cells</span>
              </div>
              {selEvent.preview.slice(0, 4).map((p, i) => (
                <div className="ba-row" key={i}>
                  <span className="ba-cell" />
                  <span className="ba-old">{previewText(p)}</span>
                </div>
              ))}
            </div>
          )}
          <div className="detail-section-title">What it affects</div>
          {selectedGroup?.kind === "sheet" ? (
            <div className="impact-row muted">
              {selectedGroup.sheet_change === "renamed"
                ? "Formulas that point at this sheet follow its new name; check anything outside the file that uses the old name."
                : selectedGroup.sheet_change === "removed"
                  ? "Everything on this sheet is gone from the new version; check no formula still relies on it."
                  : "New content that was not in the approved version: look at what it contains and whether other sheets read it."}
            </div>
          ) : selImpact.length > 0 ? (
            selImpact
              .slice(0, 4)
              .map((i) => (
                <div key={`${i.sheet}.${i.cell}`} className="impact-row">
                  <span className="impact-cell">{i.sheet}.{i.cell}</span>
                  {i.all_dependents.slice(0, 3).map((dep, j) => (
                    <span key={j} className="impact-dep">{dep}</span>
                  ))}
                  {i.all_dependents.length > 3 && <span className="impact-dep">+{i.all_dependents.length - 3} more</span>}
                  {i.all_dependents.length === 0 && <span className="impact-dep">no formulas read this cell</span>}
                </div>
              ))
          ) : (
            <div className="impact-row muted">Not referenced by any total</div>
          )}
          <div className="detail-section-title">Your decision</div>
          {report.review?.status === "signed_off" ? (
            <div className="signed-note">Signed off by {report.review.signed_by}. Decisions are frozen.</div>
          ) : (
            <>
              <div className="decision-buttons">
                <button className="decide-btn accept" disabled={busy} onClick={() => submitDecision("approved")}>
                  Accept
                </button>
                <button className="decide-btn query" disabled={busy} onClick={() => submitDecision("needs_info")}>
                  Query modeller
                </button>
                <button className="decide-btn reject" disabled={busy} onClick={() => submitDecision("rejected")}>
                  Reject
                </button>
              </div>
              <textarea
                className="comment-box"
                placeholder="Comment (goes in the report)"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
            </>
          )}
          {selDecision && <div className="current-decision">Current: {DECIDED[selDecision.choice]}{selDecision.comment ? ` — ${selDecision.comment}` : ""}</div>}
        </div>
      </div>

      <div className="ai-note">
        <div className="ai-note-title">{aiStatus ? aiNote(aiStatus) : "AI explanation is off"}</div>
        <div>There is no LLM in a plain-English summary. Every sentence links to its cells, and every number is checked against the computed diff. (AI is off unless a provider is configured with YORAITO_AI_* on the server; a summary always shows what would be sent first.)</div>
      </div>
    </>
  );
}

interface LlmStatus {
  ollama: boolean;
  ollama_models: string[];
  enabled: boolean;
  openai: boolean;
  anthropic: boolean;
}

function aiNote(s: LlmStatus): string {
  if (s.enabled) return "AI explanation is enabled on this server";
  if (s.ollama) return `AI explanation is off — a local model is installed (${s.ollama_models.join(", ")}) but no provider is configured`;
  return "AI explanation is off — no AI provider is configured on this server";
}

function badgeText(reason: string): string {
  const map: Record<string, string> = {
    value_changed: "value changed",
    formula_changed: "formula logic",
    formula_and_value: "formula + value",
    format_only: "formatting",
    cell_added: "new cell",
    cell_removed: "removed",
  };
  return map[reason] ?? reason;
}

function sheetSummary(g: ChangeGroup): string {
  if (g.sheet_change === "renamed") return "Same content under a new name";
  const first = g.preview[0] ? ` · e.g. ${previewText(g.preview[0])}` : "";
  return `${plural(g.cells, "cell")}${first}`;
}

/** A cell's value, or its formula when it has no saved value (a file that was never calculated in Excel). */
function shown(value: unknown, formula: string | null): string {
  return (value === null || value === undefined) && formula ? formula : fmt(value);
}

function previewText(p: PreviewCell): string {
  return `${p.cell}: ${fmt(p.formula ?? p.value)}`;
}

function fmt(v: unknown): string {
  if (v === null || v === undefined) return "(empty)";
  if (typeof v === "string") return v.length > 40 ? v.slice(0, 40) + "…" : v;
  return String(v);
}
