import { useEffect, useRef, useState } from "react";
import { assistant, ReviewListItem, ThreadItem } from "../api";
import { ChevronDownIcon, SearchIcon } from "./Icons";

const PAGE = 20;

/** Comparison times are stored as this computer's local time (the Activity Log reads them the same way). */
export function shortDate(value: string): string {
  const d = new Date(value.replace(" ", "T"));
  return isNaN(d.getTime()) ? "" : d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

interface Props {
  /** Every comparison the app knows (used only to name the selected one). */
  comparisons: ReviewListItem[];
  activeId: string;
  latestId: string;
  /** Changes whenever a chat gets a message, so an open list shows fresh counts. */
  refreshKey: number;
  onPick: (reviewId: string) => void;
}

/** Chooses which comparison the chat is about. It loads one page at a time and searches on the server, so it stays
 *  fast with hundreds of comparisons, and every row stays inside the chat window (long names are cut with "…"). */
export default function ThreadPicker({ comparisons, activeId, latestId, refreshKey, onPick }: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<ThreadItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const seq = useRef(0);

  const load = (offset: number) => {
    const mine = ++seq.current;
    setLoading(true);
    setError(null);
    assistant
      .threads(query, PAGE, offset)
      .then((page) => {
        if (mine !== seq.current) return;
        setItems((prev) => (offset === 0 ? page.items : [...prev, ...page.items]));
        setTotal(page.total);
      })
      .catch((e) => mine === seq.current && setError(e instanceof Error ? e.message : String(e)))
      .finally(() => mine === seq.current && setLoading(false));
  };

  // Open or search: start again from the first page (typing waits a moment so each key is not a request).
  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => load(0), query ? 250 : 0);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, query, refreshKey]);

  useEffect(() => {
    if (!open) return;
    search.current?.focus();
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const current = comparisons.find((c) => c.review_id === activeId);
  const label = current ? `${current.file_a} → ${current.file_b}` : "No comparisons yet";

  const pick = (id: string) => {
    setOpen(false);
    setQuery("");
    if (id !== activeId) onPick(id);
  };

  return (
    <div className="thread-picker" ref={box} onKeyDown={(e) => e.key === "Escape" && open && (e.stopPropagation(), setOpen(false))}>
      <button
        type="button"
        className="thread-trigger"
        onClick={() => setOpen((v) => !v)}
        disabled={!current}
        aria-haspopup="listbox"
        aria-expanded={open}
        title={current ? `${label} · ${shortDate(current.created_at)}` : undefined}
      >
        <span className="thread-trigger-text">{label}</span>
        {activeId === latestId && current && <span className="thread-badge">Latest</span>}
        <ChevronDownIcon size={14} />
      </button>

      {open && (
        <div className="thread-pop" role="listbox" aria-label="Choose a comparison">
          <label className="thread-search">
            <SearchIcon size={14} />
            <input ref={search} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search file names…" aria-label="Search comparisons" />
          </label>
          <div className="thread-list">
            {items.map((c) => (
              <button
                key={c.review_id}
                type="button"
                role="option"
                aria-selected={c.review_id === activeId}
                className={"thread-row" + (c.review_id === activeId ? " active" : "")}
                onClick={() => pick(c.review_id)}
                title={`${c.file_a} → ${c.file_b}`}
              >
                <span className="thread-name">
                  {c.file_a} → {c.file_b}
                </span>
                <span className="thread-meta">
                  {shortDate(c.created_at)} · {c.total_changes} change{c.total_changes === 1 ? "" : "s"}
                  {c.review_id === latestId && <span className="thread-badge">Latest</span>}
                  {c.messages > 0 && <span className="thread-count">{Math.ceil(c.messages / 2)} chat{c.messages > 2 ? "s" : ""}</span>}
                </span>
              </button>
            ))}
            {!loading && items.length === 0 && !error && <div className="thread-empty">{query ? "No comparison matches." : "No comparisons yet."}</div>}
            {error && <div className="thread-empty">{error}</div>}
            {loading && <div className="thread-empty">Loading…</div>}
            {!loading && items.length < total && (
              <button type="button" className="thread-more" onClick={() => load(items.length)}>
                Show more ({total - items.length} left)
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
