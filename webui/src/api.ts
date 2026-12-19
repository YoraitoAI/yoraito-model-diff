export interface FileInfo {
  name: string;
  sha256: string;
  kind: string;
  sheets: number;
  cells: number;
  formula_cells: number;
  formula_cells_with_values: number;
  saved_values: string;
}

export interface Change {
  id: string;
  sheet: string;
  cell: string;
  type: "added" | "removed" | "changed" | "format_changed";
  reason: string;
  severity: "high" | "medium" | "low";
  impact_count: number;
  old_value: unknown;
  new_value: unknown;
  old_formula: string | null;
  new_formula: string | null;
}

export interface PreviewCell {
  cell: string;
  value: string | number | boolean | null;
  formula: string | null;
}

export interface StructuralChange {
  kind: string;
  sheet: string;
  index: string; // row number or column letter
  from_index: string | null;
  count: number;
  affected_cells: number;
  blank: boolean;
  range: string | null;
  preview: PreviewCell[];
  severity: string;
}

export interface ChangeGroup {
  id: string;
  kind: "row" | "single" | "event" | "sheet";
  sheet: string;
  label: string;
  index: string | null;
  change_ids: string[];
  event: number | null;
  sheet_change: "added" | "removed" | "renamed" | null;
  cells: number;
  preview: PreviewCell[];
  severity: "high" | "medium" | "low";
}

export interface Check {
  code: string;
  severity: string;
  message: string;
  sheet: string | null;
  cell: string | null;
}

export interface Decision {
  target: string;
  choice: "approved" | "rejected" | "needs_info" | "skipped";
  comment: string;
  reviewer: string;
  at: string;
}

export interface Review {
  review_id: string;
  status: "open" | "reviewed" | "signed_off";
  decisions: Decision[];
  signed_by: string | null;
  signature: string | null;
  signed_at: string | null;
}

export interface Impact {
  sheet: string;
  cell: string;
  direct_dependents: string[];
  all_dependents: string[];
  impact_count: number;
  is_high_impact: boolean;
  impact_chain: string[][];
}

export interface SheetHeader {
  sheet: string;
  row_a: number | null;
  row_b: number | null;
}

export interface DiffReport {
  schema_version: string;
  engine_version: string;
  files: { a: FileInfo; b: FileInfo };
  summary: {
    total_changes: number;
    high_impact: number;
    checks_failed: number;
    cells_changed?: number;
    cells_added?: number;
    cells_removed?: number;
    cells_format_changed?: number;
    sheets_added?: number;
    sheets_removed?: number;
    sheets_renamed?: number;
  };
  sheets: { added: string[]; removed: string[]; renamed: { old: string; new: string }[]; unchanged: string[] };
  changes: Change[];
  structure: StructuralChange[];
  groups: ChangeGroup[];
  value_effects: unknown[];
  impact: Impact[];
  checks: Check[];
  headers: SheetHeader[];
  review: Review | null;
  warnings: string[];
}

export interface ReviewListItem {
  review_id: string;
  created_at: string;
  status: string;
  file_a: string;
  file_b: string;
  archived: boolean;
  total_changes: number;
}

/** An error from the server: `code` is its stable machine-readable reason (e.g. "files_not_kept"). */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code: string | null,
  ) {
    super(message);
  }
}

export interface AiStatus {
  configured: boolean;
  enabled?: boolean;
  provider: string;
  active_provider?: string | null;
  model?: string;
  base_url?: string;
  local?: boolean;
  api_key_saved?: boolean;
  saved?: boolean;
  source?: string;
  hint?: string | null;
  providers?: string[];
}

export interface AiSummaryResult {
  summary: string;
  payload: string;
}

/** The saved AI provider settings (never includes an API key). */
export function getAiSettings(): Promise<AiStatus> {
  return api<AiStatus>("/api/ai/settings");
}

export interface AiSettingsInput {
  provider: string;
  model?: string;
  base_url?: string;
  api_key?: string;
  clear_api_key?: boolean;
}

/** Save the AI provider chosen by the user: stored only on this computer, key never returned. */
export function saveAiSettings(input: AiSettingsInput): Promise<AiStatus & { saved?: boolean }> {
  return api("/api/ai/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

/** Ask the configured AI provider for a summary of the two files (or get the basic summary when AI is off). */
export async function generateAiSummary(fileA: File, fileB: File): Promise<AiSummaryResult> {
  const form = new FormData();
  form.append("file_a", fileA);
  form.append("file_b", fileB);
  return api<AiSummaryResult>("/api/ai-summary", { method: "POST", body: form });
}

/** Turn a failed response into an ApiError carrying the server's message and code. */
/** A server's "detail" is a sentence, or (for a request it could not read) a list of problems: always show text. */
function detailText(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const parts = detail.map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : JSON.stringify(d)));
    return parts.join("; ") || "The request was not understood.";
  }
  return JSON.stringify(detail);
}

/** "Not Found" or "not understood" from a chat call means the running program is older than this page (it was
 *  started before an update): it must be closed and started again. */
export function staleProgramText(e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  const status = e instanceof ApiError ? e.status : 0;
  return status === 404 || status === 422 || /not found/i.test(text)
    ? "This copy of the program is older than this page and does not support saved chats. Close the program (or its black window) and start it again."
    : text;
}

export async function failure(res: Response): Promise<ApiError> {
  let detail = `Request failed (${res.status})`;
  let code: string | null = null;
  try {
    const body = await res.json();
    if (body.detail) detail = detailText(body.detail);
    if (body.code) code = body.code;
  } catch {
    /* keep default */
  }
  return new ApiError(detail, res.status, code);
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) throw await failure(res);
  return res.json() as Promise<T>;
}

/** The new file with the changes painted in, opened in Excel on this computer. `opened` is false if it could not launch. */
export function openRedline(reviewId: string): Promise<{ path: string; opened: boolean }> {
  return api(`/api/review/${reviewId}/redline/open`, { method: "POST" });
}

/** The same file, saved through the browser's download. */
export async function downloadRedline(reviewId: string): Promise<void> {
  const res = await fetch(`/api/review/${reviewId}/redline`);
  if (!res.ok) throw await failure(res);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `changes-${reviewId}.xlsx`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Hide a comparison from the default list of the Activity log (nothing is deleted). */
export function setArchived(reviewId: string, archived: boolean): Promise<{ ok: boolean }> {
  return api(`/api/review/${reviewId}/${archived ? "archive" : "unarchive"}`, { method: "POST" });
}

/** Permanently remove a comparison and its saved copies of the files. `force` is needed for a signed-off one. */
export function deleteReview(reviewId: string, force = false): Promise<{ ok: boolean }> {
  return api(`/api/review/${reviewId}/delete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ force }),
  });
}

/** A zip with the two original files and the highlighted workbook, saved through the browser's download. */
export async function downloadReviewFiles(reviewId: string): Promise<void> {
  const res = await fetch(`/api/review/${reviewId}/download`);
  if (!res.ok) throw await failure(res);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `comparison-${reviewId}.zip`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** "Not Found" means the running program is an older copy without the Excel export: it must be restarted. */
export function excelErrorText(e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  return /not found|404/i.test(text)
    ? "This copy of the program is older than this page and has no Excel export. Close the program (or its black window) and start it again, then compare again."
    : text;
}

// ---------------------------------------------------------------- AI assistant (opt-in chat)
// The provider, model and key are the ones in AI settings (above); this is only the chat's own switch and questions.

export interface AssistantStatus {
  enabled: boolean; // the switch is on AND a provider is set up
  configured: boolean; // a provider is set up in AI settings
  provider: string | null;
  label: string | null;
  model: string | null;
  local: boolean; // true: nothing leaves this computer
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

const jsonPost = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** An answer, what it was built from ("Help: ...", the comparison, matching changes) and any warnings about it. */
export interface AssistantReply {
  reply: string;
  sources: string[];
  notes: string[];
}

export const assistant = {
  status: () => api<AssistantStatus>("/api/assistant/status"),
  setEnabled: (enabled: boolean) => api<AssistantStatus>("/api/assistant/enabled", jsonPost({ enabled })),
  /** The exact text a question sends along with it. */
  context: (reviewId: string | null) =>
    api<{ context: string }>("/api/assistant/context" + (reviewId ? `?review_id=${encodeURIComponent(reviewId)}` : "")),
  chat: (messages: ChatMessage[], reviewId: string | null) =>
    api<AssistantReply>("/api/assistant/chat", jsonPost({ messages, review_id: reviewId })),

  // One saved conversation per comparison (kept on this computer by the server).
  /** One page of comparisons for the picker, newest first, with how many messages each chat has. */
  threads: (query: string, limit: number, offset: number) =>
    api<ThreadPage>(`/api/assistant/threads?q=${encodeURIComponent(query)}&limit=${limit}&offset=${offset}`),
  /** The newest messages of a comparison's chat (pass `before` to get older ones). */
  history: (reviewId: string | null, before?: number) =>
    api<HistoryPage>(
      "/api/assistant/history?" +
        [reviewId ? `review_id=${encodeURIComponent(reviewId)}` : "", before ? `before=${before}` : ""].filter(Boolean).join("&"),
    ),
  clear: (reviewId: string | null) =>
    api<{ cleared: string }>("/api/assistant/history" + (reviewId ? `?review_id=${encodeURIComponent(reviewId)}` : ""), { method: "DELETE" }),
  /** Ask in a comparison's chat: the server keeps the conversation, so only the new question is sent. */
  ask: (question: string, reviewId: string | null) =>
    api<AskReply>("/api/assistant/chat", jsonPost({ question, review_id: reviewId })),
};

export interface ThreadItem {
  review_id: string;
  created_at: string;
  file_a: string;
  file_b: string;
  total_changes: number;
  messages: number;
  last_at: string | null;
}
export interface ThreadPage {
  items: ThreadItem[];
  total: number;
  latest_id: string | null;
}
export interface SavedMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources: string[];
  notes: string[];
  created_at: string;
}
export interface HistoryPage {
  review_id: string | null;
  thread: string;
  messages: SavedMessage[];
  has_more: boolean;
}
export interface AskReply extends AssistantReply {
  review_id: string | null;
  messages: SavedMessage[];
}
