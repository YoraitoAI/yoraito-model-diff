import { KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import { assistant, AssistantStatus, ReviewListItem, SavedMessage } from "../api";
import { CloseIcon, SendIcon, SparklesIcon, TrashIcon } from "./Icons";
import Markdown from "./Markdown";
import ThreadPicker from "./ThreadPicker";

interface Props {
  status: AssistantStatus;
  comparisons: ReviewListItem[] | null;
}

/** A message on screen: saved ones have a real id; the question being answered has a negative one. */
type Shown = Omit<SavedMessage, "created_at"> & { created_at?: string };

const SUGGESTIONS = [
  "Summarize this report",
  "What are the riskiest changes?",
  "Which formulas changed?",
  "What did I compare recently?",
];

/** The small round AI button at the bottom right, and the chat it opens. Only shown while AI is switched on.
 *
 *  Each comparison has its own saved conversation. Picking another comparison shows that comparison's chat (or an
 *  empty one), so questions about different files never mix. */
export default function AssistantWidget({ status, comparisons }: Props) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Shown[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<string | null>(null); // the conversation a question is being answered for
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string>("");
  const [shared, setShared] = useState<string | null>(null);
  const [showShared, setShowShared] = useState(false);
  const [chatVersion, setChatVersion] = useState(0);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const keepScroll = useRef(false);
  const loadSeq = useRef(0);
  const inflight = useRef<{ key: string; question: string } | null>(null);

  const live = (comparisons ?? []).filter((c) => !c.archived);
  const latestId = live.length ? live[live.length - 1].review_id : "";
  // A comparison picked earlier may have been deleted since; then the newest one is shown.
  const activeId = live.some((c) => c.review_id === picked) ? picked : latestId;
  const activeRef = useRef(activeId);
  activeRef.current = activeId;
  const busy = pending !== null && pending === activeId;

  // Show the saved conversation of the selected comparison (newest page; "Load earlier" fetches older ones).
  useEffect(() => {
    if (!open) return;
    const mine = ++loadSeq.current;
    setMessages([]);
    setHasMore(false);
    setError(null);
    assistant
      .history(activeId || null)
      .then((page) => {
        if (mine !== loadSeq.current) return;
        const waiting = inflight.current && inflight.current.key === activeId ? inflight.current.question : null;
        setMessages([...page.messages, ...(waiting ? [{ id: -1, role: "user" as const, content: waiting, sources: [], notes: [] }] : [])]);
        setHasMore(page.has_more);
      })
      .catch((e) => mine === loadSeq.current && setError(e instanceof Error ? e.message : String(e)));
  }, [open, activeId]);

  useEffect(() => {
    if (keepScroll.current) keepScroll.current = false;
    else endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, busy, open]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open, activeId]);

  // What is shared is looked up when it is shown, and again when the comparison it is about changes.
  useEffect(() => {
    if (!showShared) return;
    let stale = false;
    setShared(null);
    assistant
      .context(activeId || null)
      .then((r) => !stale && setShared(r.context))
      .catch((e) => !stale && setShared(e instanceof Error ? e.message : String(e)));
    return () => {
      stale = true;
    };
  }, [showShared, activeId, comparisons]);

  const loadEarlier = useCallback(() => {
    const oldest = messages.find((m) => m.id > 0);
    if (!oldest) return;
    const mine = loadSeq.current;
    assistant
      .history(activeId || null, oldest.id)
      .then((page) => {
        if (mine !== loadSeq.current) return;
        keepScroll.current = true;
        setMessages((prev) => [...page.messages, ...prev]);
        setHasMore(page.has_more);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [messages, activeId]);

  const send = async (text: string) => {
    const question = text.trim();
    if (!question || pending !== null) return;
    const key = activeId;
    setMessages((prev) => [...prev, { id: -1, role: "user", content: question, sources: [], notes: [] }]);
    setDraft("");
    setError(null);
    setPending(key);
    inflight.current = { key, question };
    try {
      const r = await assistant.ask(question, key || null);
      // The server saved both messages under this comparison. Show them only if it is still the one on screen.
      if (activeRef.current === key) setMessages((prev) => [...prev.filter((m) => m.id !== -1), ...r.messages]);
      setChatVersion((v) => v + 1);
    } catch (e) {
      if (activeRef.current === key) {
        setMessages((prev) => prev.filter((m) => m.id !== -1));
        setDraft(question);
        setError(e instanceof Error ? e.message : String(e));
      }
    } finally {
      inflight.current = null;
      setPending(null);
      inputRef.current?.focus();
    }
  };

  const clearChat = async () => {
    if (!window.confirm("Clear this comparison's chat? Other comparisons' chats are not affected.")) return;
    try {
      await assistant.clear(activeId || null);
      setMessages([]);
      setHasMore(false);
      setError(null);
      setChatVersion((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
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
  const hasSaved = messages.some((m) => m.id > 0);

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
            {hasSaved && (
              <button type="button" className="icon-btn" onClick={() => void clearChat()} title="Clear this chat" aria-label="Clear this chat">
                <TrashIcon size={15} />
              </button>
            )}
            <button type="button" className="icon-btn" onClick={() => setOpen(false)} title="Close" aria-label="Close assistant">
              <CloseIcon size={16} />
            </button>
          </header>

          <div className="assistant-about">
            <span>About</span>
            <ThreadPicker comparisons={live} activeId={activeId} latestId={latestId} refreshKey={chatVersion} onPick={setPicked} />
          </div>

          <div className="assistant-body" aria-live="polite">
            {hasMore && (
              <button type="button" className="thread-more" onClick={loadEarlier}>
                Load earlier messages
              </button>
            )}
            {messages.length === 0 && !error && (
              <div className="assistant-empty">
                <p>
                  {live.length === 0
                    ? "Compare two files first to ask about their changes. You can still ask how the app works."
                    : "New chat for this comparison. Ask about its changes, the Excel file, or how the app works."}
                </p>
                <div className="assistant-chips">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} type="button" className="chip-btn" onClick={() => void send(s)} disabled={pending !== null}>
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) =>
              m.role === "user" ? (
                <div key={m.id > 0 ? m.id : `u${i}`} className="bubble from-user">
                  {m.content}
                </div>
              ) : (
                <div key={m.id} className="bubble from-ai">
                  <Markdown text={m.content} />
                  {m.notes?.map((n) => (
                    <div key={n} className="bubble-note warn">
                      {n}
                    </div>
                  ))}
                  {!!m.sources?.length && <div className="bubble-note">Based on: {m.sources.join(" · ")}</div>}
                </div>
              ),
            )}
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
            <button type="button" className="send-btn" onClick={() => void send(draft)} disabled={pending !== null || !draft.trim()} aria-label="Send">
              <SendIcon size={17} />
            </button>
            <div className="assistant-foot-links">
              <button type="button" className="link-btn" onClick={() => setShowShared((v) => !v)}>
                {showShared ? "Hide what is shared" : "What is shared?"}
              </button>
              <span className="assistant-privacy">Chats are saved on this computer, one per comparison.</span>
            </div>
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
