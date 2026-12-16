"""Impact calculation: build dependency graph and find downstream dependents."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from openpyxl.utils import column_index_from_string, get_column_letter

from yoraito_model_diff.parser import Model, Sheet, Cell
from yoraito_model_diff.formula import extract_references

MAX_COL, MAX_ROW = 16384, 1048576  # Excel's grid limits (bounds for A:A / 2:3 style references)
_END_RE = re.compile(r"^([A-Za-z]{1,3})?(\d{1,7})?$")
_COORD_RE = re.compile(r"^([A-Z]+)(\d+)$")


def _split_sheet(ref: str) -> tuple[str | None, str]:
    """Split ``Sheet!A1``, ``'My Sheet'!A1:B2`` into (sheet name or None, address part)."""
    if ref.startswith("'"):
        i = 1
        while i < len(ref):
            if ref[i] == "'":
                if i + 1 < len(ref) and ref[i + 1] == "'":  # escaped quote
                    i += 2
                    continue
                break
            i += 1
        if i + 1 < len(ref) and ref[i + 1] == "!":
            return ref[1:i].replace("''", "'"), ref[i + 2:]
        return None, ref
    if "!" in ref:
        sheet, rest = ref.split("!", 1)
        return sheet, rest
    return None, ref


def _parse_bounds(address: str) -> tuple[int, int, int, int] | None:
    """(col_lo, col_hi, row_lo, row_hi) for ``A1``, ``A1:B5``, ``A:A`` or ``2:3``; None if not an address."""
    parts = address.replace("$", "").split(":")
    if len(parts) == 1:
        parts = parts * 2
    if len(parts) != 2:
        return None
    cols: list[int] = []
    rows: list[int] = []
    for part in parts:
        m = _END_RE.match(part.split("!")[-1])  # tolerate Sheet1!A1:Sheet1!B2
        if not m or not (m.group(1) or m.group(2)):
            return None
        try:
            if m.group(1):
                cols.append(column_index_from_string(m.group(1).upper()))
        except ValueError:
            return None
        if m.group(2):
            rows.append(int(m.group(2)))
    col_lo, col_hi = (min(cols), max(cols)) if cols else (1, MAX_COL)
    row_lo, row_hi = (min(rows), max(rows)) if rows else (1, MAX_ROW)
    return col_lo, col_hi, row_lo, row_hi


@dataclass
class DependencyNode:
    """A node in the dependency graph."""
    sheet: str
    cell_ref: str
    formula: str | None = None
    value: Any = None
    dependents: set[str] = field(default_factory=set)  # set of "sheet!ref" keys
    dependencies: set[str] = field(default_factory=set)  # set of "sheet!ref" keys


@dataclass
class ImpactResult:
    """Result of impact analysis for a changed cell."""
    sheet: str
    cell_ref: str
    change_type: str
    direct_dependents: list[str] = field(default_factory=list)
    all_dependents: list[str] = field(default_factory=list)
    impact_count: int = 0
    is_high_impact: bool = False
    impact_chain: list[list[str]] = field(default_factory=list)


class DependencyGraph:
    """Build and query a dependency graph from a parsed model."""

    def __init__(self, model: Model):
        self.model = model
        self.nodes: dict[str, DependencyNode] = {}  # "sheet!ref" -> node
        self._build()

    def _key(self, sheet: str, ref: str) -> str:
        return f"{sheet}!{ref}"

    def _build(self):
        """Build the dependency graph from all formulas in the model."""
        # First, create nodes for all cells (and remember each cell's numeric coordinates)
        self._coords: dict[str, dict[str, tuple[int, int]]] = {}
        for sheet_name, sheet in self.model.sheets.items():
            coords = {}
            for ref, cell in sheet.cells.items():
                key = self._key(sheet_name, ref)
                self.nodes[key] = DependencyNode(
                    sheet=sheet_name,
                    cell_ref=ref,
                    formula=cell.formula,
                    value=cell.value,
                )
                m = _COORD_RE.match(ref)
                if m:
                    coords[ref] = (column_index_from_string(m.group(1)), int(m.group(2)))
            self._coords[sheet_name] = coords

        # Then, add dependencies from formulas. A range such as SUM(A1:A5) depends on
        # EVERY cell inside it, not just the first one.
        for sheet_name, sheet in self.model.sheets.items():
            for ref, cell in sheet.cells.items():
                if not cell.formula:
                    continue
                key = self._key(sheet_name, ref)
                for dep in extract_references(cell.formula):
                    for dep_key in self._resolve_reference(dep, sheet_name):
                        if dep_key != key and dep_key in self.nodes:
                            self.nodes[key].dependencies.add(dep_key)
                            self.nodes[dep_key].dependents.add(key)

    def _resolve_reference(self, ref: str, current_sheet: str, _depth: int = 0) -> list[str]:
        """Resolve a formula operand to the node keys of every existing cell it covers.

        Handles A1, A1:B5, A:A, 2:3, Sheet!A1, 'My Sheet'!A1:B5 and defined names.
        Unqualified references mean the formula's own sheet.
        """
        sheet_name, address = _split_sheet(ref)
        target = sheet_name if sheet_name is not None else current_sheet

        bounds = _parse_bounds(address)
        if bounds is None:
            # Not an address: maybe a defined name (sheet-scoped names are stored as "Sheet!Name")
            if _depth >= 3:
                return []
            for name in (f"{current_sheet}!{ref}", ref):
                named = self.model.named_ranges.get(name)
                if named is not None:
                    return self._resolve_reference(named.ref, current_sheet, _depth + 1)
            return []

        if target not in self.model.sheets:
            return []
        col_lo, col_hi, row_lo, row_hi = bounds
        coords = self._coords[target]
        area = (col_hi - col_lo + 1) * (row_hi - row_lo + 1)

        keys = []
        if area <= len(coords):
            # small range: enumerate addresses
            for row in range(row_lo, row_hi + 1):
                for col in range(col_lo, col_hi + 1):
                    addr = f"{get_column_letter(col)}{row}"
                    if addr in coords:
                        keys.append(self._key(target, addr))
        else:
            # huge range (A:A): scan the cells that actually exist
            for addr, (col, row) in coords.items():
                if col_lo <= col <= col_hi and row_lo <= row <= row_hi:
                    keys.append(self._key(target, addr))
        return keys

    def get_dependents(self, sheet: str, ref: str, transitive: bool = True) -> list[str]:
        """Get all cells that depend on the given cell.

        Args:
            sheet: Sheet name
            ref: Cell reference (e.g., "A1")
            transitive: If True, include all transitive dependents

        Returns:
            List of "sheet!ref" keys of dependent cells
        """
        key = self._key(sheet, ref)
        if key not in self.nodes:
            return []

        if not transitive:
            return sorted(self.nodes[key].dependents)

        # BFS to find all transitive dependents
        visited = set()
        queue = deque(self.nodes[key].dependents)
        result = []

        while queue:
            dep = queue.popleft()
            if dep in visited:
                continue
            visited.add(dep)
            result.append(dep)
            if dep in self.nodes:
                for next_dep in self.nodes[dep].dependents:
                    if next_dep not in visited:
                        queue.append(next_dep)

        return sorted(result)

    def get_dependencies(self, sheet: str, ref: str, transitive: bool = True) -> list[str]:
        """Get all cells that the given cell depends on.

        Args:
            sheet: Sheet name
            ref: Cell reference (e.g., "A1")
            transitive: If True, include all transitive dependencies

        Returns:
            List of "sheet!ref" keys of dependency cells
        """
        key = self._key(sheet, ref)
        if key not in self.nodes:
            return []

        if not transitive:
            return sorted(self.nodes[key].dependencies)

        # BFS to find all transitive dependencies
        visited = set()
        queue = deque(self.nodes[key].dependencies)
        result = []

        while queue:
            dep = queue.popleft()
            if dep in visited:
                continue
            visited.add(dep)
            result.append(dep)
            if dep in self.nodes:
                for next_dep in self.nodes[dep].dependencies:
                    if next_dep not in visited:
                        queue.append(next_dep)

        return sorted(result)

    def get_impact_chain(self, sheet: str, ref: str) -> list[list[str]]:
        """Get all paths from the changed cell to its dependents.

        Returns a list of paths, where each path is a list of "sheet!ref" keys.
        """
        key = self._key(sheet, ref)
        if key not in self.nodes:
            return []

        chains = []
        # Direct dependents
        for dep in self.nodes[key].dependents:
            chains.append([key, dep])
            # Find chains through this dependent
            if dep in self.nodes:
                for next_dep in self.nodes[dep].dependents:
                    chains.append([key, dep, next_dep])

        return chains


def analyze_impact(model: Model, changed_cells: list[tuple[str, str, str]]) -> list[ImpactResult]:
    """Analyze the impact of changed cells.

    Args:
        model: The parsed model (file B - the "after" state)
        changed_cells: List of (sheet, ref, change_type) tuples

    Returns:
        List of ImpactResult for each changed cell
    """
    graph = DependencyGraph(model)
    results = []

    for sheet, ref, change_type in changed_cells:
        dependents = graph.get_dependents(sheet, ref)
        chains = graph.get_impact_chain(sheet, ref)

        result = ImpactResult(
            sheet=sheet,
            cell_ref=ref,
            change_type=change_type,
            direct_dependents=sorted(graph.nodes.get(graph._key(sheet, ref), DependencyNode("", "")).dependents),
            all_dependents=dependents,
            impact_count=len(dependents),
            is_high_impact=len(dependents) > 10,
            impact_chain=chains,
        )
        results.append(result)

    return results


def analyze_impact_from_diff(model_b: Model, diff_result) -> list[ImpactResult]:
    """Analyze impact from a DiffResult.

    Uses model_b (the "after" state) to build the dependency graph,
    and analyzes all changed cells from the diff.
    """
    changed_cells = []
    for change in diff_result.cell_changes:
        if change.change_type in ("changed", "removed"):
            changed_cells.append((change.sheet, change.cell_ref, change.change_type))

    return analyze_impact(model_b, changed_cells)


def impact_for_cell(model: Model, sheet: str, cell: str):
    """Impact of one cell, as the schema object used by every surface."""
    from yoraito_model_diff.schema import Impact
    r = analyze_impact(model, [(sheet, cell, "changed")])[0]
    from yoraito_model_diff.labels import address_labels
    return Impact(sheet=r.sheet, cell=r.cell_ref, direct_dependents=r.direct_dependents,
                  all_dependents=r.all_dependents, impact_count=r.impact_count,
                  is_high_impact=r.is_high_impact, impact_chain=r.impact_chain,
                  labels=address_labels(model, [f"{r.sheet}!{r.cell_ref}", *r.all_dependents]))
