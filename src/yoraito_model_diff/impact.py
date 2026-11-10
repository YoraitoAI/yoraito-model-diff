"""Impact calculation: build dependency graph and find downstream dependents."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from yoraito_model_diff.parser import Model, Sheet, Cell
from yoraito_model_diff.formula import extract_dependencies, parse_formula

# Regex to match cell references
CELL_REF_RE = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_.]*!)?\$?[A-Z]{1,3}\$?\d{1,7}")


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
        # First, create nodes for all cells
        for sheet_name, sheet in self.model.sheets.items():
            for ref, cell in sheet.cells.items():
                key = self._key(sheet_name, ref)
                self.nodes[key] = DependencyNode(
                    sheet=sheet_name,
                    cell_ref=ref,
                    formula=cell.formula,
                    value=cell.value,
                )

        # Then, add dependencies from formulas
        for sheet_name, sheet in self.model.sheets.items():
            for ref, cell in sheet.cells.items():
                if not cell.formula:
                    continue
                key = self._key(sheet_name, ref)
                deps = extract_dependencies(cell.formula)
                for dep in deps:
                    # Resolve dependency to a node key
                    dep_key = self._resolve_dep(dep, sheet_name)
                    if dep_key and dep_key in self.nodes:
                        self.nodes[key].dependencies.add(dep_key)
                        self.nodes[dep_key].dependents.add(key)

    def _resolve_dep(self, dep: str, current_sheet: str) -> str | None:
        """Resolve a dependency reference to a node key."""
        # Handle sheet-qualified references like Sheet1!A1
        if "!" in dep:
            parts = dep.split("!", 1)
            sheet_name = parts[0]
            ref = parts[1].replace("$", "")
            if sheet_name in self.model.sheets:
                return self._key(sheet_name, ref)
            return None

        # Handle range references like A1:A10 - use first cell
        if ":" in dep:
            dep = dep.split(":")[0]

        ref = dep.replace("$", "")
        # Try current sheet first
        key = self._key(current_sheet, ref)
        if key in self.nodes:
            return key

        # Try all sheets
        for sheet_name in self.model.sheets:
            key = self._key(sheet_name, ref)
            if key in self.nodes:
                return key

        return None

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
