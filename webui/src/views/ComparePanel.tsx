import { useEffect, useState } from "react";
import { api, ApiError, downloadRedline, excelErrorText, openRedline } from "../api";

export interface PanelTarget {
  reviewId: string;
  nameA: string;
  nameB: string;
}

interface Props {
  target: PanelTarget;
  onClose: () => void;
}

/** Where a new spreadsheet is created; the downloaded file is then brought in with File → Import → Upload. */
const GOOGLE_SHEETS_URL = "https://sheets.new";

/** The small panel for one past comparison: two choices, Excel or Google Sheets. */
export default function ComparePanel({ target, onClose }: Props) {
  const { reviewId } = target;
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [needFiles, setNeedFiles] = useState(false);
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  /** A comparison made before the app kept a copy of the files: ask for the two files once, then carry on. */
  const handleError = (e: unknown) => {
    if (e instanceof ApiError && e.code === "files_not_kept") {
      setNeedFiles(true);
      setMessage(null);
    } else {
      setMessage(excelErrorText(e));
    }
  };

  const openInExcel = async () => {
    setBusy(true);
    setMessage("Opening Excel…");
    try {
      const r = await openRedline(reviewId);
      setMessage(
        r.opened
          ? "Opened in Excel. Use File → Save As there to keep it."
          : `Excel could not be started automatically. The file is saved at ${r.path}`,
      );
    } catch (e) {
      handleError(e);
    } finally {
      setBusy(false);
    }
  };

  /** Google Sheets cannot read a file from this computer by itself, so: download it, and open Sheets to import it. */
  const openInGoogleSheets = async () => {
    const tab = window.open("about:blank", "_blank"); // opened now, while the click still counts, to avoid the pop-up blocker
    setBusy(true);
    setMessage(null);
    try {
      await downloadRedline(reviewId);
      if (tab) tab.location.href = GOOGLE_SHEETS_URL;
      setMessage(
        `The Google Sheets tab is blank on purpose: Google cannot receive the file by itself.\n` +
          `1. In that tab choose File → Import → Upload.\n` +
          `2. Pick changes-${reviewId}.xlsx from your Downloads folder.\n` +
          `3. Choose "Replace spreadsheet" and Import data.\n` +
          `Colours and notes are kept. This upload is the only step that sends the file to Google.`,
      );
    } catch (e) {
      tab?.close();
      handleError(e);
    } finally {
      setBusy(false);
    }
  };

  const attachFiles = async () => {
    if (!fileA || !fileB) return;
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file_a", fileA);
      form.append("file_b", fileB);
      await api(`/api/review/${reviewId}/files`, { method: "POST", body: form });
      setNeedFiles(false);
      setFileA(null);
      setFileB(null);
      setMessage("Files saved. Choose Excel or Google Sheets again.");
    } catch (e) {
      setMessage(excelErrorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" role="dialog" aria-label="Open comparison" onClick={(e) => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose} aria-label="Close">
          ×
        </button>
        <div className="modal-title">Open this comparison</div>
        <div className="modal-files">
          {target.nameA} → {target.nameB}
        </div>

        {needFiles && (
          <div className="attach-files">
            <strong>One-time step:</strong> this comparison was made before the app kept a copy of the files. Choose
            the same two files you compared (checked against this comparison).
            <label>
              Before: <input type="file" accept=".xlsx,.csv" onChange={(e) => setFileA(e.target.files?.[0] ?? null)} />
            </label>
            <label>
              After: <input type="file" accept=".xlsx,.csv" onChange={(e) => setFileB(e.target.files?.[0] ?? null)} />
            </label>
            <button className="primary-btn small" disabled={!fileA || !fileB || busy} onClick={attachFiles}>
              Save
            </button>
          </div>
        )}

        <div className="modal-actions">
          <button className="primary-btn" disabled={busy} onClick={openInExcel}>
            Open in Excel
          </button>
          <button className="secondary-btn" disabled={busy} onClick={openInGoogleSheets}>
            Open in Google Sheets
          </button>
        </div>

        {message && <div className="modal-message">{message}</div>}
      </div>
    </div>
  );
}
