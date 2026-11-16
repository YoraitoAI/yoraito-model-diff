import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError, deleteReview, downloadReviewFiles, ReviewListItem, setArchived } from "../api";
import ComparePanel, { PanelTarget } from "./ComparePanel";
import {
  ArchiveIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  ChevronUpIcon,
  ClockIcon,
  DotsIcon,
  DownloadIcon,
  ExcelIcon,
  ExternalIcon,
  EyeIcon,
  FilterIcon,
  SearchIcon,
  SortIcon,
  TrashIcon,
} from "./Icons";

interface Props {
  comparisons: ReviewListItem[] | null;
  refresh: () => void;
}

type Key = "all" | "completed" | "with" | "none" | "archived";
type DateRange = "any" | "today" | "7d" | "30d";

const KEYS: { key: Key; label: string }[] = [
  { key: "all", label: "All" },
  { key: "completed", label: "Completed" },
  { key: "with", label: "With Changes" },
  { key: "none", label: "No Changes" },
  { key: "archived", label: "Archived" },
];
const DROPDOWN_LABEL: Record<Key, string> = {
  all: "All Comparisons",
  completed: "Completed",
  with: "With Changes",
  none: "No Changes",
  archived: "Archived",
};
const PAGE_SIZES = [10, 25, 50];

function matches(r: ReviewListItem, key: Key): boolean {
  switch (key) {
    case "all":
      return true;
    case "completed":
      return !r.archived;
    case "with":
      return r.total_changes > 0;
    case "none":
      return r.total_changes === 0;
    default:
      return r.archived;
  }
}

/** "2026-11-14 12:03:05.123" -> a Date (null if it cannot be read). */
function parse(text: string): Date | null {
  const d = new Date(text.replace(" ", "T"));
  return Number.isNaN(d.getTime()) ? null : d;
}

function when(text: string): string {
  const d = parse(text);
  return d ? d.toLocaleString("en-US", { month: "short", day: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : text;
}

function inRange(text: string, range: DateRange): boolean {
  if (range === "any") return true;
  const d = parse(text);
  if (!d) return true;
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  if (range === "7d") start.setDate(start.getDate() - 6);
  if (range === "30d") start.setDate(start.getDate() - 29);
  return d >= start;
}

function ResultBadge({ n }: { n: number }) {
  if (n === 0) {
    return (
      <span className="result-badge none">
        <CheckCircleIcon size={13} /> No Changes
      </span>
    );
  }
  return (
    <span className={"result-badge " + (n >= 10 ? "many" : "some")}>
      <span className="dot-mark" /> {n} {n === 1 ? "Change" : "Changes"}
    </span>
  );
}

interface MenuProps {
  item: ReviewListItem;
  onOpen: () => void;
  onDownload: () => void;
  onArchive: () => void;
  onDelete: () => void;
}

/**
 * The three dots at the end of a row: Open Comparison, Download Files, Archive (or Unarchive), Delete.
 * The menu is drawn on top of the whole page (not inside the table), so the table's scrolling and its pinned
 * Actions column can neither clip it nor draw the next row over it.
 */
function RowMenu({ item, onOpen, onDownload, onArchive, onDelete }: MenuProps) {
  const [pos, setPos] = useState<{ right: number; top?: number; bottom?: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const open = pos !== null;

  useEffect(() => {
    if (!open) return;
    const close = () => setPos(null);
    const away = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!menu.current?.contains(t) && !button.current?.contains(t)) close();
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && close();
    document.addEventListener("mousedown", away);
    window.addEventListener("keydown", esc);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true); // any scrolling (the page or the table) closes it
    return () => {
      document.removeEventListener("mousedown", away);
      window.removeEventListener("keydown", esc);
      window.removeEventListener("resize", close);
      window.removeEventListener("scroll", close, true);
    };
  }, [open]);

  const toggle = () => {
    if (open || !button.current) return setPos(null);
    const r = button.current.getBoundingClientRect();
    const right = window.innerWidth - r.right;
    // Open upwards when there is no room below (the last rows of the table).
    setPos(window.innerHeight - r.bottom < 210 ? { right, bottom: window.innerHeight - r.top + 4 } : { right, top: r.bottom + 4 });
  };
  const choose = (fn: () => void) => () => {
    setPos(null);
    fn();
  };

  return (
    <div className="row-menu">
      <button ref={button} className="dots-btn" onClick={toggle} aria-label="More actions" aria-haspopup="menu" aria-expanded={open}>
        <DotsIcon size={18} />
      </button>
      {pos &&
        createPortal(
          <div ref={menu} className="menu" role="menu" style={{ right: pos.right, top: pos.top, bottom: pos.bottom }}>
            <button role="menuitem" onClick={choose(onOpen)}>
              <EyeIcon size={16} /> Open Comparison
            </button>
            <button role="menuitem" onClick={choose(onDownload)}>
              <DownloadIcon size={16} /> Download Files
            </button>
            <button role="menuitem" onClick={choose(onArchive)}>
              <ArchiveIcon size={16} /> {item.archived ? "Unarchive" : "Archive"}
            </button>
            <button role="menuitem" className="danger" onClick={choose(onDelete)}>
              <TrashIcon size={16} /> Delete
            </button>
          </div>,
          document.body,
        )}
    </div>
  );
}

/** The Activity Log: every comparison made on this computer, with search, filters, sorting and paging. */
export default function ActivityView({ comparisons, refresh }: Props) {
  const [query, setQuery] = useState("");
  const [keys, setKeys] = useState<Set<Key>>(new Set<Key>(["all"]));
  const [range, setRange] = useState<DateRange>("any");
  const [draftKeys, setDraftKeys] = useState<Set<Key>>(new Set<Key>(["all"]));
  const [draftRange, setDraftRange] = useState<DateRange>("any");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [newestFirst, setNewestFirst] = useState(true);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [panel, setPanel] = useState<PanelTarget | null>(null);
  const [confirm, setConfirm] = useState<ReviewListItem[] | null>(null);
  const [notice, setNotice] = useState<{ text: string; bad: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const filterBox = useRef<HTMLDivElement>(null);
  const allBox = useRef<HTMLInputElement>(null);

  const all = comparisons ?? [];

  const counts = useMemo(
    () => Object.fromEntries(KEYS.map(({ key }) => [key, all.filter((r) => matches(r, key)).length])) as Record<Key, number>,
    [all],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const everything = keys.has("all") || keys.size === 0;
    const list = all
      .filter((r) => everything || [...keys].some((k) => matches(r, k)))
      .filter((r) => inRange(r.created_at, range))
      .filter((r) => !q || r.file_a.toLowerCase().includes(q) || r.file_b.toLowerCase().includes(q));
    list.sort((x, y) => (x.created_at < y.created_at ? -1 : x.created_at > y.created_at ? 1 : 0));
    return newestFirst ? list.reverse() : list;
  }, [all, query, keys, range, newestFirst]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages);
  const start = (current - 1) * pageSize;
  const rows = filtered.slice(start, start + pageSize);

  // Back to the first page whenever the list changes shape.
  useEffect(() => setPage(1), [query, keys, range, pageSize]);
  // Forget selected rows that no longer exist (deleted elsewhere).
  useEffect(() => {
    setPicked((was) => {
      const ids = new Set(all.map((r) => r.review_id));
      const next = new Set([...was].filter((id) => ids.has(id)));
      return next.size === was.size ? was : next;
    });
  }, [all]);

  const pageIds = rows.map((r) => r.review_id);
  const allPicked = pageIds.length > 0 && pageIds.every((id) => picked.has(id));
  const somePicked = pageIds.some((id) => picked.has(id));
  useEffect(() => {
    if (allBox.current) allBox.current.indeterminate = somePicked && !allPicked;
  }, [somePicked, allPicked]);

  // Close the Filters popover on an outside click or Escape.
  useEffect(() => {
    if (!filtersOpen) return;
    const away = (e: MouseEvent) => {
      if (!filterBox.current?.contains(e.target as Node)) setFiltersOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setFiltersOpen(false);
    document.addEventListener("mousedown", away);
    window.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      window.removeEventListener("keydown", esc);
    };
  }, [filtersOpen]);

  const filtersActive = !(keys.has("all") && keys.size === 1) || range !== "any";

  const chip = (key: Key) => {
    const on = keys.has(key);
    return (
      <button key={key} className={"chip " + key + (on ? " active" : "")} onClick={() => setKeys(new Set<Key>([key]))} aria-pressed={on}>
        {key === "completed" && <CheckCircleIcon size={14} />}
        {key === "with" && <span className="dot-mark amber" />}
        {key === "none" && <CheckCircleIcon size={14} />}
        {key === "archived" && <ArchiveIcon size={14} />}
        {KEYS.find((k) => k.key === key)!.label} ({counts[key] ?? 0})
      </button>
    );
  };

  const openFilters = () => {
    if (!filtersOpen) {
      setDraftKeys(new Set(keys));
      setDraftRange(range);
    }
    setFiltersOpen(!filtersOpen);
  };
  const toggleDraft = (key: Key) => {
    const next = new Set(draftKeys);
    if (key === "all") {
      next.clear();
      next.add("all");
    } else {
      next.delete("all");
      if (next.has(key)) next.delete(key);
      else next.add(key);
      if (next.size === 0) next.add("all");
    }
    setDraftKeys(next);
  };
  const applyFilters = () => {
    setKeys(new Set(draftKeys));
    setRange(draftRange);
    setFiltersOpen(false);
  };
  const clearFilters = () => {
    setKeys(new Set<Key>(["all"]));
    setRange("any");
    setDraftKeys(new Set<Key>(["all"]));
    setDraftRange("any");
    setQuery("");
    setFiltersOpen(false);
  };

  const say = (text: string, bad = false) => setNotice({ text, bad });
  const fail = (e: unknown) => say(e instanceof Error ? e.message : String(e), true);
  const target = (r: ReviewListItem): PanelTarget => ({ reviewId: r.review_id, nameA: r.file_a, nameB: r.file_b });

  const archive = async (items: ReviewListItem[]) => {
    try {
      for (const item of items) await setArchived(item.review_id, !item.archived);
      const un = items.length === 1 && items[0].archived;
      say(un ? "Moved back out of the archive." : `Archived ${items.length === 1 ? "the comparison" : `${items.length} comparisons`}. Choose the Archived tab to see ${items.length === 1 ? "it" : "them"} again.`);
      setPicked(new Set());
      refresh();
    } catch (e) {
      fail(e);
    }
  };

  const download = async (item: ReviewListItem) => {
    say("Preparing the files…");
    try {
      await downloadReviewFiles(item.review_id);
      say("Downloaded: the original files and the highlighted workbook, in one zip.");
    } catch (e) {
      if (e instanceof ApiError && e.code === "files_not_kept") {
        say("This comparison has no saved copy of its files (it was made before the app kept them), so there is nothing to download. Click Open to attach the two files once.", true);
      } else fail(e);
    }
  };

  const reallyDelete = async () => {
    if (!confirm) return;
    setBusy(true);
    try {
      for (const item of confirm) await deleteReview(item.review_id, item.status === "signed_off");
      say(confirm.length === 1 ? "Deleted." : `Deleted ${confirm.length} comparisons.`);
      setPicked(new Set());
      setConfirm(null);
      refresh();
    } catch (e) {
      setConfirm(null);
      fail(e);
      refresh();
    } finally {
      setBusy(false);
    }
  };

  const togglePage = () => {
    setPicked((was) => {
      const next = new Set(was);
      if (allPicked) pageIds.forEach((id) => next.delete(id));
      else pageIds.forEach((id) => next.add(id));
      return next;
    });
  };
  const togglePick = (id: string) =>
    setPicked((was) => {
      const next = new Set(was);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const pickedItems = all.filter((r) => picked.has(r.review_id));

  const pageButtons = (): (number | "…")[] => {
    if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
    const set = new Set([1, pages, current - 1, current, current + 1]);
    const out: (number | "…")[] = [];
    let last = 0;
    for (const n of [...set].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b)) {
      if (n - last > 1) out.push("…");
      out.push(n);
      last = n;
    }
    return out;
  };

  return (
    <>
      <header className="page-head activity-head">
        <span className="page-icon plain">
          <ClockIcon size={34} />
        </span>
        <div className="grow">
          <h1>Activity Log</h1>
          <p className="subtitle">All your comparison history, including results and file actions.</p>
        </div>
        <div className="search-box">
          <SearchIcon size={18} />
          <input
            type="search"
            placeholder="Search by file name…"
            aria-label="Search comparisons by file name"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="filters-wrap" ref={filterBox}>
          <button className={"outline-btn filters-btn" + (filtersActive ? " on" : "")} onClick={openFilters} aria-expanded={filtersOpen} aria-haspopup="dialog">
            <FilterIcon size={16} /> Filters {filtersOpen ? <ChevronUpIcon size={14} /> : <ChevronDownIcon size={14} />}
          </button>
          {filtersOpen && (
            <div className="filters-pop" role="dialog" aria-label="Filters">
              {KEYS.map(({ key }) => (
                <label key={key} className="check-row">
                  <input type="checkbox" checked={draftKeys.has(key)} onChange={() => toggleDraft(key)} />
                  {DROPDOWN_LABEL[key]}
                </label>
              ))}
              <div className="pop-divider" />
              <label className="pop-field">
                Date
                <select value={draftRange} onChange={(e) => setDraftRange(e.target.value as DateRange)} aria-label="Filter by date">
                  <option value="any">Any date</option>
                  <option value="today">Today</option>
                  <option value="7d">Last 7 days</option>
                  <option value="30d">Last 30 days</option>
                </select>
              </label>
              <div className="pop-actions">
                <button className="outline-btn" onClick={clearFilters}>
                  Clear
                </button>
                <button className="primary-btn small" onClick={applyFilters}>
                  Apply
                </button>
              </div>
            </div>
          )}
        </div>
      </header>

      <div className="chips" role="group" aria-label="Quick filters">
        {KEYS.map(({ key }) => chip(key))}
      </div>

      {notice && (
        <div className={"notice" + (notice.bad ? " bad" : "")} onClick={() => setNotice(null)} role="status">
          {notice.text}
        </div>
      )}

      {pickedItems.length > 0 && (
        <div className="bulk-bar">
          <strong>{pickedItems.length} selected</strong>
          <button className="outline-btn" onClick={() => archive(pickedItems)}>
            <ArchiveIcon size={15} /> {pickedItems.every((r) => r.archived) ? "Unarchive" : "Archive"}
          </button>
          <button className="outline-btn danger" onClick={() => setConfirm(pickedItems)}>
            <TrashIcon size={15} /> Delete
          </button>
          <button className="link-btn" onClick={() => setPicked(new Set())}>
            Clear selection
          </button>
        </div>
      )}

      <div className="table-card">
        <div className="table-scroll">
        <table className="grid activity-table">
          <thead>
            <tr>
              <th className="check-col">
                <input ref={allBox} type="checkbox" checked={allPicked} onChange={togglePage} aria-label="Select all comparisons on this page" disabled={rows.length === 0} />
              </th>
              <th>
                <button className="sort-btn" onClick={() => setNewestFirst(!newestFirst)} aria-label={`Sort by date, ${newestFirst ? "newest" : "oldest"} first`}>
                  Date &amp; Time <SortIcon size={13} />
                </button>
              </th>
              <th>Earlier Version</th>
              <th>New Version</th>
              <th>Result</th>
              <th>Status</th>
              <th className="actions-col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={7} className="empty">
                  {comparisons === null
                    ? "Loading…"
                    : all.length === 0
                      ? "No comparisons yet. Compare two files and they appear here."
                      : "No comparisons match these filters."}
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <tr key={r.review_id} className={(r.archived ? "archived " : "") + (picked.has(r.review_id) ? "picked" : "")}>
                <td className="check-col">
                  <input type="checkbox" checked={picked.has(r.review_id)} onChange={() => togglePick(r.review_id)} aria-label={`Select ${r.file_a} to ${r.file_b}`} />
                </td>
                <td className="when-col">{when(r.created_at)}</td>
                <td>
                  <span className="file-cell" title={r.file_a}>
                    <ExcelIcon size={20} />
                    <span className="file-cell-name">{r.file_a}</span>
                  </span>
                </td>
                <td>
                  <span className="file-cell" title={r.file_b}>
                    <ExcelIcon size={20} />
                    <span className="file-cell-name">{r.file_b}</span>
                  </span>
                </td>
                <td>
                  <ResultBadge n={r.total_changes} />
                </td>
                <td className="status-col">{r.archived ? "Archived" : "Completed"}</td>
                <td className="actions-col">
                  <div className="row-actions">
                    <button className="open-btn" onClick={() => setPanel(target(r))}>
                      <ExternalIcon size={14} /> Open
                    </button>
                    <RowMenu
                      item={r}
                      onOpen={() => setPanel(target(r))}
                      onDownload={() => download(r)}
                      onArchive={() => archive([r])}
                      onDelete={() => setConfirm([r])}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>

        <div className="table-foot">
          <span className="showing">
            {filtered.length === 0 ? "Showing 0 comparisons" : `Showing ${start + 1}–${Math.min(start + pageSize, filtered.length)} of ${filtered.length} comparisons`}
          </span>
          <div className="pager" aria-label="Pages">
            {pageButtons().map((n, i) =>
              n === "…" ? (
                <span key={`gap${i}`} className="gap">
                  …
                </span>
              ) : (
                <button key={n} className={"page-btn" + (n === current ? " active" : "")} onClick={() => setPage(n)} aria-current={n === current ? "page" : undefined}>
                  {n}
                </button>
              ),
            )}
            <button className="page-btn next" onClick={() => setPage(current + 1)} disabled={current >= pages}>
              Next <ChevronRightIcon size={14} />
            </button>
          </div>
          <label className="per-page">
            Rows per page
            <select value={pageSize} onChange={(e) => setPageSize(Number(e.target.value))}>
              {PAGE_SIZES.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {panel && <ComparePanel key={panel.reviewId} target={panel} onClose={() => setPanel(null)} />}

      {confirm && (
        <div className="modal-backdrop" onClick={() => !busy && setConfirm(null)}>
          <div className="modal" role="alertdialog" aria-label="Delete comparison" onClick={(e) => e.stopPropagation()}>
            <div className="modal-title">{confirm.length === 1 ? "Delete this comparison?" : `Delete ${confirm.length} comparisons?`}</div>
            <div className="modal-files">
              {confirm.length === 1 ? `${confirm[0].file_a} → ${confirm[0].file_b}` : "The selected comparisons"}
            </div>
            <p className="modal-text">
              This permanently removes {confirm.length === 1 ? "the comparison" : "these comparisons"} and the copies of the Excel files that Yoraito saved on this
              computer. Your original files elsewhere are not touched. This cannot be undone.
              {confirm.some((r) => r.status === "signed_off") && " At least one was signed off, so its signed record is removed too."}
            </p>
            <div className="modal-actions">
              <button className="secondary-btn" onClick={() => setConfirm(null)} disabled={busy}>
                Cancel
              </button>
              <button className="danger-btn" onClick={reallyDelete} disabled={busy}>
                {busy ? "Deleting…" : "Delete permanently"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
