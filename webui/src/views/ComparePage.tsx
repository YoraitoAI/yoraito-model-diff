import { DragEvent, KeyboardEvent, MouseEvent, RefObject, useRef, useState } from "react";
import { AiStatus, api, DiffReport, downloadRedline, excelErrorText, generateAiSummary, openRedline } from "../api";
import { ChangeSummary, ComparisonPreview } from "./ChangePreview";
import { CalendarIcon, CheckCircleIcon, DocIcon, DownloadIcon, ExcelIcon, PlusIcon, SparklesIcon, SwapIcon, TrashIcon, UploadIcon } from "./Icons";

interface Props {
  refresh: () => void;
  aiStatus: AiStatus | null;
  onOpenAiSettings: () => void;
}

interface Result {
  reviewId: string;
  report: DiffReport;
  seconds: number;
}

interface AiResult {
  summary: string;
  payload: string;
}

type Side = "a" | "b";

const ACCEPT = /\.(xlsx|xls|csv)$/i;

function modified(file: File): string {
  return new Date(file.lastModified).toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
}

/** The Compare page: choose two files, compare, then see the biggest changes and a summary. */
export default function ComparePage({ refresh, aiStatus, onOpenAiSettings }: Props) {
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [dragging, setDragging] = useState<Side | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiResult, setAiResult] = useState<AiResult | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);
  const inputA = useRef<HTMLInputElement>(null);
  const inputB = useRef<HTMLInputElement>(null);

  // Changing either file means the result on screen is no longer about the chosen files.
  const forgetResult = () => {
    setResult(null);
    setStatus(null);
    setAiResult(null);
    setAiError(null);
  };

  const choose = (side: Side, file: File | null) => {
    (side === "a" ? setFileA : setFileB)(file);
    forgetResult();
  };

  const clear = (side: Side) => (e: MouseEvent) => {
    e.preventDefault();
    e.stopPropagation(); // the card itself opens the file picker
    const input = side === "a" ? inputA.current : inputB.current;
    if (input) input.value = ""; // so the same file can be chosen again
    choose(side, null);
  };

  const newComparison = () => {
    for (const input of [inputA.current, inputB.current]) if (input) input.value = "";
    setFileA(null);
    setFileB(null);
    forgetResult();
  };

  const drop = (side: Side) => (e: DragEvent) => {
    e.preventDefault();
    setDragging(null);
    const file = e.dataTransfer.files?.[0];
    if (!file) return;
    if (!ACCEPT.test(file.name)) {
      setStatus("Please choose an Excel (.xlsx) or .csv file.");
      return;
    }
    choose(side, file);
  };

  const compare = async () => {
    if (!fileA || !fileB || busy) return;
    setBusy(true);
    setStatus(null);
    setResult(null);
    const started = performance.now();
    try {
      const form = new FormData();
      form.append("file_a", fileA);
      form.append("file_b", fileB);
      const r = await api<{ review_id: string; report: DiffReport }>("/api/review/start", { method: "POST", body: form });
      const seconds = (performance.now() - started) / 1000;
      setResult({ reviewId: r.review_id, report: r.report, seconds });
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

  const openFullReport = async () => {
    if (!result) return;
    setStatus("Opening Excel…");
    try {
      const opened = await openRedline(result.reviewId);
      setStatus(
        opened.opened
          ? "Opened in Excel. Use File → Save As there to keep it."
          : `Excel could not be started automatically. The file is saved at ${opened.path}`,
      );
    } catch (e) {
      setStatus(excelErrorText(e));
    }
  };

  const download = async () => {
    if (!result) return;
    try {
      await downloadRedline(result.reviewId);
      setStatus("The highlighted workbook was downloaded.");
    } catch (e) {
      setStatus(excelErrorText(e));
    }
  };

  const generateSummary = async () => {
    if (!fileA || !fileB || aiBusy) return;
    setAiBusy(true);
    setAiError(null);
    setAiResult(null);
    try {
      setAiResult(await generateAiSummary(fileA, fileB));
    } catch (e) {
      setAiError(e instanceof Error ? e.message : String(e));
    } finally {
      setAiBusy(false);
    }
  };

  const card = (side: Side, file: File | null, input: RefObject<HTMLInputElement>) => {
    const before = side === "a";
    const title = before ? "Earlier Version (Before)" : "New Version (After)";
    const pick = () => input.current?.click();
    const onKey = (e: KeyboardEvent) => {
      if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        pick();
      }
    };
    return (
      <>
        {/* A div, not a label: a label would also "click" the Clear button inside it. */}
        <div
          className={"file-card" + (file ? " filled" : "") + (dragging === side ? " dragging" : "")}
          role="button"
          tabIndex={0}
          onClick={pick}
          onKeyDown={onKey}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(side);
          }}
          onDragLeave={() => setDragging(null)}
          onDrop={drop(side)}
        >
          <div className="file-card-head">
            <span className="file-card-icon">
              <CalendarIcon size={18} />
            </span>
            <span className="file-card-title">{title}</span>
            {file && (
              <button className="outline-btn clear-btn" onClick={clear(side)} aria-label={`Clear the ${before ? "earlier" : "new"} version`}>
                <TrashIcon size={14} /> Clear
              </button>
            )}
          </div>
          {file ? (
            <div className="file-body">
              <ExcelIcon size={40} />
              <div className="file-text">
                <div className="file-name" title={file.name}>
                  {file.name}
                </div>
                <div className="file-meta">
                  {(file.size / 1024).toFixed(0)} KB <span className="bar">|</span> Updated: {modified(file)}
                </div>
              </div>
            </div>
          ) : (
            <div className="file-body empty">
              <span className="upload-glyph">
                <UploadIcon size={24} />
              </span>
              <div className="file-text">
                <div className="file-name">Choose the {before ? "earlier" : "new"} workbook</div>
                <div className="file-meta">Click to browse or drop a file here · .xlsx or .csv</div>
              </div>
            </div>
          )}
        </div>
        <input
          ref={input}
          type="file"
          accept=".xlsx,.xls,.csv"
          style={{ display: "none" }}
          onChange={(e) => choose(side, e.target.files?.[0] ?? null)}
        />
      </>
    );
  };

  return (
    <>
      <header className="page-head">
        <span className="page-icon">
          <DocIcon size={26} />
        </span>
        <div>
          <h1>Compare Two Excel Versions</h1>
          <p className="subtitle">Upload the earlier and new version of your Excel file to identify added, changed and deleted data.</p>
        </div>
        <div className="head-art" aria-hidden="true">
          <ExcelIcon size={44} />
          <SwapIcon size={24} />
          <ExcelIcon size={44} />
        </div>
      </header>

      <div className="file-cards">
        {card("a", fileA, inputA)}
        {card("b", fileB, inputB)}
      </div>

      <div className="center-row">
        <button className="primary-btn big" onClick={compare} disabled={!fileA || !fileB || busy}>
          <SwapIcon size={20} /> {busy ? "Comparing…" : "Compare Versions"}
        </button>
      </div>
      {status && (
        <div className="status-line" role="status">
          {status}
        </div>
      )}

      {result && (
        <>
          <div className="result-grid">
            <ComparisonPreview report={result.report} onFullReport={openFullReport} />
            <ChangeSummary report={result.report} />
          </div>
          <div className="result-foot">
            <span className="done">
              <CheckCircleIcon size={18} /> Comparison completed in {result.seconds < 10 ? result.seconds.toFixed(1) : Math.round(result.seconds)} seconds
            </span>
            <div className="foot-actions">
              <button className="outline-btn big" onClick={newComparison}>
                <PlusIcon size={16} /> New Comparison
              </button>
              <button className="outline-btn big" onClick={download}>
                <DownloadIcon size={16} /> Download Report (Excel)
              </button>
            </div>
          </div>
          <section className="panel ai-panel" aria-label="AI summary">
            <div className="panel-head">
              <span className="panel-icon">
                <SparklesIcon size={20} />
              </span>
              <div className="panel-titles">
                <h2>AI summary</h2>
                <div className="panel-sub">
                  {aiStatus?.configured
                    ? `Uses ${aiStatus.active_provider || aiStatus.provider}${aiStatus.model ? ` (${aiStatus.model})` : ""}${aiStatus.local ? " on this computer" : "; the diff text is sent to that provider"}.`
                    : "Optional and off unless you choose a provider."}
                </div>
              </div>
              {aiStatus?.configured && (
                <button className="outline-btn" onClick={generateSummary} disabled={aiBusy}>
                  <SparklesIcon size={14} /> {aiBusy ? "Generating…" : aiResult ? "Regenerate" : "Generate AI summary"}
                </button>
              )}
            </div>
            {!aiStatus?.configured ? (
              <>
                <p className="ai-off-note">
                  {aiStatus?.hint || "AI is off. Open AI settings to choose a local Ollama model or a cloud provider."}
                </p>
                <button className="outline-btn" onClick={onOpenAiSettings}>
                  Open AI settings
                </button>
              </>
            ) : (
              <>
                {!aiResult && !aiBusy && !aiError && (
                  <p className="ai-off-note">
                    A short plain-English explanation of the changes. Every sentence is checked against the diff;
                    cell citations and numbers that do not appear in the diff are flagged.
                  </p>
                )}
                {aiBusy && <p className="ai-off-note">Generating summary…</p>}
                {aiError && (
                  <div className="form-error" role="alert">
                    {aiError}
                  </div>
                )}
                {aiResult && (
                  <>
                    <pre className="ai-summary-text">{aiResult.summary}</pre>
                    <details className="ai-prompt-details">
                      <summary>What was sent to the model</summary>
                      <pre>{aiResult.payload}</pre>
                    </details>
                  </>
                )}
              </>
            )}
          </section>
        </>
      )}
    </>
  );
}
