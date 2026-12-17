import { KeyboardEvent, useEffect, useRef, useState } from "react";
import { assistant, AssistantStatus, ChatMessage, ReviewListItem } from "../api";

/** A message as shown: an answer also carries what it was built from and any warnings. */
interface Shown extends ChatMessage {
  sources?: string[];
  notes?: string[];
}
import { CloseIcon, SendIcon, SparklesIcon, TrashIcon } from "./Icons";

interface Props {
  status: AssistantStatus;
  comparisons: ReviewListItem[] | null;
}

const SUGGESTIONS = [
  "Summarize this report",
  "What are the riskiest changes?",
  "Which formulas changed?",
  "What did I compare recently?",
];

/** Comparison times are stored as this computer's local time (the Activity Log reads them the same way). */
function shortDate(value: string): string {
  const d = new Date(value.replace(" ", "T"));
  return isNaN(d.getTime()) ? "" : d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

/** The small round AI button at the bottom right, and the chat it opens. Only shown while AI is switched on. */
export default function AssistantWidget({ status, comparisons }: Props) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Shown[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reviewId, setReviewId] = useState<string>(""); // "" = the most recent comparison
  const [shared, setShared] = useState<string | null>(null);
  const [showShared, setShowShared] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const recent = (comparisons ?? []).filter((c) => !c.archived).slice().reverse().slice(0, 10);
  // A comparison picked earlier may have been deleted since.
  const selected = recent.some((c) => c.review_id === reviewId) ? reviewId : "";

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, busy, open]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  // What is shared is looked up when it is shown, and again when the comparison it is about changes.
  useEffect(() => {
    if (!showShared) return;
    let stale = false;
    setShared(null);
    assistant.context(selected || null)
      .then((r) => !stale && setShared(r.context))
      .catch((e) => !stale && setShared(e instanceof Error ? e.message : String(e)));
    return () => {
      stale = true;
    };
  }, [showShared, selected, comparisons]);

  const send = async (text: string) => {
    const question = text.trim();
    if (!question || busy) return;
    const next: Shown[] = [...messages, { role: "user", content: question }];
    setMessages(next);
    setDraft("");
    setError(null);
    setBusy(true);
    try {
      const r = await assistant.chat(next.map(({ role, content }) => ({ role, content })), selected || null);
      setMessages([...next, { role: "assistant", content: r.reply, sources: r.sources, notes: r.notes }]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
      inputRef.current?.focus();
    }
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(draft);
    }
    if (e.key === "Escape") setOpen(false);
  };

  const where = status.local ? "Runs on this computer" : `Questions go to ${status.label}`;

  return (
    <div className="assistant">
      {open && (
        <section className="assistant-panel" role="dialog" aria-label="AI assistant">
          <header className="assistant-head">
            <span className="assistant-badge">
              <SparklesIcon size={16} />
            </span>
            <div className="assistant-titles">
              <strong>Yoraito AI</strong>
              <span>{where}</span>
            </div>
            {messages.length > 0 && (
              <button type="button" className="icon-btn" onClick={() => { setMessages([]); setError(null); }} title="Clear chat" aria-label="Clear chat">
                <TrashIcon size={15} />
              </button>
            )}
            <button type="button" className="icon-btn" onClick={() => setOpen(false)} title="Close" aria-label="Close assistant">
              <CloseIcon size={16} />
            </button>
          </header>

          <label className="assistant-about">
            <span>About</span>
            <select value={selected} onChange={(e) => setReviewId(e.target.value)} disabled={recent.length === 0}>
              <option value="">{recent.length ? "Latest comparison" : "No comparisons yet"}</option>
              {recent.map((c) => (
                <option key={c.review_id} value={c.review_id}>
                  {c.file_a} → {c.file_b} · {shortDate(c.created_at)}
                </option>
              ))}
            </select>
          </label>

          <div className="assistant-body" aria-live="polite">
            {messages.length === 0 && (
              <div className="assistant-empty">
                <p>
                  Ask about the result, the Excel file, or your recent comparisons.
                  {recent.length === 0 && " Compare two files first to ask about their changes."}
                </p>
                <div className="assistant-chips">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} type="button" className="chip-btn" onClick={() => void send(s)} disabled={busy}>
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={"bubble " + (m.role === "user" ? "from-user" : "from-ai")}>
                {m.content}
                {m.notes?.map((n) => (
                  <div key={n} className="bubble-note warn">
                    {n}
                  </div>
                ))}
                {!!m.sources?.length && <div className="bubble-note">Based on: {m.sources.join(" · ")}</div>}
              </div>
            ))}
            {busy && <div className="bubble from-ai thinking">Thinking…</div>}
            {error && <div className="bubble error">{error}</div>}
            <div ref={endRef} />
          </div>

          {showShared && (
            <div className="assistant-shared">
              <div className="assistant-shared-head">
                <strong>What is shared</strong> with every question{status.local ? " (it stays on this computer)" : ""}:
              </div>
              <p className="assistant-shared-hint">
                Each question also carries the few help topics and changes that match it. They are listed under the answer.
              </p>
              <pre>{shared ?? "Loading…"}</pre>
            </div>
          )}

          <footer className="assistant-foot">
            <textarea
              ref={inputRef}
              rows={2}
              value={draft}
              maxLength={4000}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKey}
              placeholder="Ask about your comparison…"
              aria-label="Your question"
            />
            <button type="button" className="send-btn" onClick={() => void send(draft)} disabled={busy || !draft.trim()} aria-label="Send">
              <SendIcon size={17} />
            </button>
            <button type="button" className="link-btn" onClick={() => setShowShared((v) => !v)}>
              {showShared ? "Hide what is shared" : "What is shared?"}
            </button>
          </footer>
        </section>
      )}
      <button
        type="button"
        className={"assistant-fab" + (open ? " open" : "")}
        onClick={() => setOpen((v) => !v)}
        aria-label={open ? "Close AI assistant" : "Open AI assistant"}
        aria-expanded={open}
        title="AI assistant"
      >
        {open ? <CloseIcon size={22} /> : <SparklesIcon size={24} />}
      </button>
    </div>
  );
}
