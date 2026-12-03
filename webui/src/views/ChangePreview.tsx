import { DiffReport } from "../api";
import { ExternalIcon, LayersIcon, PencilIcon, PlusIcon, TrashIcon } from "./Icons";
import { Kind, KIND_LABEL, previewLine, totals } from "./summary";

const SHOWN = 5;

export function KindBadge({ kind }: { kind: Kind }) {
  const icon = kind === "added" ? <PlusIcon size={12} /> : kind === "deleted" ? <TrashIcon size={12} /> : <PencilIcon size={12} />;
  return (
    <span className={`kind-badge ${kind}`}>
      {icon}
      {KIND_LABEL[kind]}
    </span>
  );
}

interface Props {
  report: DiffReport;
  onFullReport: () => void;
}

/** "Comparison Preview": the first five items of the ranked list, so you know what to look at first. */
export function ComparisonPreview({ report, onFullReport }: Props) {
  const byId = new Map(report.changes.map((c) => [c.id, c]));
  const lines = report.groups.slice(0, SHOWN).map((g) => previewLine(g, report, byId));
  const total = report.groups.length;

  return (
    <section className="panel preview-panel" aria-label="Comparison preview">
      <div className="panel-head">
        <span className="panel-icon">
          <LayersIcon size={20} />
        </span>
        <div className="panel-titles">
          <h2>Comparison Preview</h2>
          <div className="panel-sub">
            {lines.length === 0 ? "No differences found" : `Top ${lines.length} significant change${lines.length === 1 ? "" : "s"} across sheets`}
          </div>
        </div>
        <button className="outline-btn" onClick={onFullReport} title="Open the highlighted workbook in Excel">
          Full Report <ExternalIcon size={14} />
        </button>
      </div>
      {lines.length === 0 ? (
        <div className="preview-empty">The two files are the same.</div>
      ) : (
        <table className="grid preview-table">
          <thead>
            <tr>
              <th className="num-col">#</th>
              <th>Sheet Name</th>
              <th>Location</th>
              <th>Change Details</th>
              <th>Type</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l, i) => (
              <tr key={l.key}>
                <td className="num-col">{i + 1}</td>
                <td className="strong" title={l.sheet}>
                  {l.sheet}
                </td>
                <td>{l.where}</td>
                <td className="details" title={l.details}>
                  {l.details}
                </td>
                <td>
                  <KindBadge kind={l.kind} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {total > lines.length && (
        <div className="preview-more">+ {total - lines.length} more in the Excel file, each with a link on its first sheet.</div>
      )}
    </section>
  );
}

/** "Change Summary": Added / Modified / Deleted / Sheets Changed. */
export function ChangeSummary({ report }: { report: DiffReport }) {
  const t = totals(report);
  const tile = (cls: string, icon: JSX.Element, n: number, label: string) => (
    <div className={`tile ${cls}`}>
      <span className="tile-icon">{icon}</span>
      <span className="tile-n">{n}</span>
      <span className="tile-label">{label}</span>
    </div>
  );
  return (
    <section className="panel summary-panel" aria-label="Change summary">
      <div className="panel-head">
        <span className="panel-icon">
          <BarsGlyph />
        </span>
        <div className="panel-titles">
          <h2>Change Summary</h2>
          <div className="panel-sub">Overall changes between the two versions</div>
        </div>
      </div>
      <div className="tiles">
        {tile("added", <PlusIcon size={22} />, t.added, "Added")}
        {tile("modified", <PencilIcon size={22} />, t.modified, "Modified")}
        {tile("deleted", <TrashIcon size={22} />, t.deleted, "Deleted")}
        {tile("sheets", <LayersIcon size={22} />, t.sheetsChanged, t.sheetsChanged === 1 ? "Sheet Changed" : "Sheets Changed")}
      </div>
      <div className="totals-bar">
        <span>
          Total Changes: <strong>{t.total}</strong>
        </span>
        <span className="sep" />
        <span>
          Sheets Compared: <strong>{t.sheetsCompared}</strong>
        </span>
      </div>
    </section>
  );
}

function BarsGlyph() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M5 20V11M12 20V4M19 20v-6" />
    </svg>
  );
}
