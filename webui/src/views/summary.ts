import { Change, ChangeGroup, DiffReport, StructuralChange } from "../api";

export type Kind = "added" | "modified" | "deleted";

export const KIND_LABEL: Record<Kind, string> = { added: "Added", modified: "Modified", deleted: "Deleted" };

export interface Totals {
  added: number;
  modified: number;
  deleted: number;
  sheetsChanged: number;
  sheetsCompared: number;
  total: number;
}

/**
 * The counts for the Change Summary tiles. Every item the engine counts (a cell, an inserted/deleted/moved
 * row or column, an added/removed/renamed sheet) lands in exactly one tile, so Added + Modified + Deleted is
 * the same "total changes" number the engine reports.
 */
export function totals(report: DiffReport): Totals {
  const s = report.summary;
  const events = (suffix: string) => report.structure.filter((e) => e.kind.endsWith(suffix)).length;
  const sheets = new Set<string>([
    ...report.changes.map((c) => c.sheet),
    ...report.structure.map((e) => e.sheet),
    ...report.sheets.added,
    ...report.sheets.removed,
    ...report.sheets.renamed.map((r) => r.new),
  ]);
  return {
    added: (s.cells_added ?? 0) + events("_inserted") + report.sheets.added.length,
    deleted: (s.cells_removed ?? 0) + events("_deleted") + report.sheets.removed.length,
    modified: (s.cells_changed ?? 0) + (s.cells_format_changed ?? 0) + events("_moved") + report.sheets.renamed.length,
    sheetsChanged: sheets.size,
    sheetsCompared: Math.max(report.files.a.sheets, report.files.b.sheets),
    total: s.total_changes,
  };
}

const NUMBER = new Intl.NumberFormat("en-US", { maximumFractionDigits: 6 });

function isNumber(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

function short(raw: string, limit = 38): string {
  return raw.length > limit ? raw.slice(0, limit - 1) + "…" : raw;
}

function shown(value: unknown, formula: string | null): string {
  if (formula) return short(formula.startsWith("=") ? formula : `=${formula}`);
  if (value === null || value === undefined || value === "") return "(empty)";
  return short(isNumber(value) ? NUMBER.format(value) : String(value));
}

export interface PreviewLine {
  key: string;
  sheet: string;
  where: string;
  details: string;
  kind: Kind;
}

function cellLine(c: Change): { details: string; kind: Kind } {
  if (c.type === "added") return { kind: "added", details: `New cell: ${shown(c.new_value, c.new_formula)}` };
  if (c.type === "removed") return { kind: "deleted", details: `Cell removed: ${shown(c.old_value, c.old_formula)}` };
  if (c.type === "format_changed") return { kind: "modified", details: "Number format changed" };
  if (c.old_formula || c.new_formula) {
    return { kind: "modified", details: `Formula updated: ${shown(c.old_value, c.old_formula)} → ${shown(c.new_value, c.new_formula)}` };
  }
  if (isNumber(c.old_value) && isNumber(c.new_value)) {
    const delta = c.new_value - c.old_value;
    const sign = delta >= 0 ? "+" : "−";
    return {
      kind: "modified",
      details: `${NUMBER.format(c.old_value)} → ${NUMBER.format(c.new_value)} (${sign}${NUMBER.format(Math.abs(delta))})`,
    };
  }
  return { kind: "modified", details: `${shown(c.old_value, null)} → ${shown(c.new_value, null)}` };
}

function firstText(e: StructuralChange): string {
  const hit = e.preview.find((p) => typeof p.value === "string" && p.value !== "") ?? e.preview[0];
  return hit ? short(String(hit.formula ?? hit.value ?? ""), 34) : "";
}

function eventLine(e: StructuralChange, label: string): { where: string; details: string; kind: Kind } {
  const axis = e.kind.startsWith("row") ? "row" : "column";
  const where = /^(Rows?|Columns?) \S+/.exec(label)?.[0] ?? label;
  const what = firstText(e);
  const tail = what ? `: ${what}` : "";
  if (e.kind.endsWith("_inserted")) return { where, kind: "added", details: `New ${axis}${e.count > 1 ? "s" : ""} added${tail}` };
  if (e.kind.endsWith("_deleted")) return { where, kind: "deleted", details: `${axis[0].toUpperCase()}${axis.slice(1)}${e.count > 1 ? "s" : ""} removed${tail}` };
  return { where, kind: "modified", details: `${axis[0].toUpperCase()}${axis.slice(1)}${e.count > 1 ? "s" : ""} moved${tail}` };
}

/** One line of the preview table for a ranked group. */
export function previewLine(g: ChangeGroup, report: DiffReport, byId: Map<string, Change>): PreviewLine {
  const base = { key: g.id, sheet: g.sheet };
  const changes = g.change_ids.map((id) => byId.get(id)).filter((c): c is Change => !!c);
  if (g.kind === "single" && changes[0]) return { ...base, where: changes[0].cell, ...cellLine(changes[0]) };
  if (g.kind === "row" && changes[0]) {
    const first = cellLine(changes[0]);
    return {
      ...base,
      where: g.label,
      kind: changes.every((c) => c.type === changes[0].type) ? first.kind : "modified",
      details: `${changes.length} cells changed, e.g. ${changes[0].cell}: ${first.details}`,
    };
  }
  if (g.kind === "event" && g.event !== null && report.structure[g.event]) {
    return { ...base, ...eventLine(report.structure[g.event], g.label) };
  }
  const kind: Kind = g.sheet_change === "added" ? "added" : g.sheet_change === "removed" ? "deleted" : "modified";
  return { ...base, where: "–", kind, details: g.label };
}
