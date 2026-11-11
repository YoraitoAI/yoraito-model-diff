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
  kind: string;
  reason: string;
  severity: "high" | "medium" | "low";
  impact_count: number;
  old_value: unknown;
  new_value: unknown;
  old_formula: string | null;
  new_formula: string | null;
}

export interface StructuralChange {
  kind: string;
  sheet: string;
  index: number;
  count: number;
  affected_cells: number;
  preview: string[];
  severity: string;
}

export interface ChangeGroup {
  id: string;
  kind: string;
  sheet: string;
  label: string;
  index: number;
  change_ids: string[];
  event: number | null;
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
  dependents: string[];
}

export interface DiffReport {
  schema_version: string;
  engine_version: string;
  files: { a: FileInfo; b: FileInfo };
  summary: {
    total_changes: number;
    high_impact: number;
    checks_failed: number;
  };
  sheets: { added: string[]; removed: string[]; renamed: string[]; unchanged: string[] };
  changes: Change[];
  structure: StructuralChange[];
  groups: ChangeGroup[];
  value_effects: unknown[];
  impact: Impact[];
  checks: Check[];
  review: Review | null;
  warnings: string[];
}

export interface ReviewListItem {
  review_id: string;
  created_at: string;
  status: string;
  file_a: string;
  file_b: string;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body.detail) detail = body.detail;
    } catch {
      /* keep default */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function decide(
  reviewId: string,
  target: string,
  choice: Decision["choice"],
  comment: string,
  reviewer: string,
): Promise<{ status: string; report: DiffReport }> {
  return api(`/api/review/${reviewId}/decide`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target, choice, comment, reviewer }),
  });
}
