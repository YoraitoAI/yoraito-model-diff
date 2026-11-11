"""Formula analysis: parse, compare, and analyze Excel formulas."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from openpyxl.formula import Tokenizer
from openpyxl.formula.tokenizer import TokenizerError

# Regex to match cell references like A1, $B$2, A1:B10, Sheet1!A1
CELL_REF_RE = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_.]*!)?\$?[A-Z]{1,3}\$?\d{1,7}(?::\$?[A-Z]{1,3}\$?\d{1,7})?")

# Regex to match function names like SUM, AVERAGE, IF, VLOOKUP
FUNCTION_RE = re.compile(r"\b([A-Z][A-Z0-9_.]*)\s*\(")

# A whole operand that is a plain cell or A1:B2 range, optionally sheet-qualified ('My Sheet'!A1)
CELL_OPERAND_RE = re.compile(
    r"(?:(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!)?"
    r"\$?[A-Za-z]{1,3}\$?\d{1,7}(?::\$?[A-Za-z]{1,3}\$?\d{1,7})?"
)


def _tokenize(formula: str):
    """Tokens of a formula, or None if openpyxl cannot tokenize it (callers fall back to regex)."""
    try:
        return Tokenizer(formula).items
    except TokenizerError:
        return None


def extract_references(formula: str) -> list[str]:
    """Every reference-like operand in a formula, exactly as written.

    Unlike a regex over the raw text this ignores string literals ("Q1 2024"),
    function names (LOG10, ATAN2) and understands quoted sheet names. It also
    returns whole-column/row ranges (A:A, 2:3) and defined names (GrowthRate),
    which the caller must resolve.
    """
    if not formula or not formula.startswith("="):
        return []
    tokens = _tokenize(formula)
    if tokens is None:
        return [m.group(0) for m in CELL_REF_RE.finditer(formula)]
    refs: list[str] = []
    for tok in tokens:
        if tok.type == "OPERAND" and tok.subtype == "RANGE" and tok.value not in refs:
            refs.append(tok.value)
    return refs


@dataclass
class FormulaInfo:
    """Parsed information about a formula."""
    raw: str
    functions: list[str] = field(default_factory=list)
    cell_refs: list[str] = field(default_factory=list)
    range_refs: list[str] = field(default_factory=list)
    has_conditional: bool = False
    has_lookup: bool = False
    has_aggregation: bool = False

    def normalized(self) -> str:
        """Normalize formula for comparison (remove $, lowercase)."""
        return self.raw.replace("$", "").lower().strip()


@dataclass
class FormulaChange:
    """Details about how a formula changed."""
    old_formula: str
    new_formula: str
    functions_added: list[str] = field(default_factory=list)
    functions_removed: list[str] = field(default_factory=list)
    functions_changed: list[str] = field(default_factory=list)
    refs_added: list[str] = field(default_factory=list)
    refs_removed: list[str] = field(default_factory=list)
    refs_changed: list[str] = field(default_factory=list)
    range_changed: bool = False
    is_structural: bool = False  # True if the formula structure changed significantly


def parse_formula(formula: str) -> FormulaInfo:
    """Parse a formula and extract its components."""
    if not formula or not formula.startswith("="):
        return FormulaInfo(raw=formula or "")

    info = FormulaInfo(raw=formula)
    tokens = _tokenize(formula)

    if tokens is None:
        # Fallback for formulas openpyxl cannot tokenize
        func_names = [m.group(1).upper() for m in FUNCTION_RE.finditer(formula)]
        operands = [m.group(0) for m in CELL_REF_RE.finditer(formula)]
    else:
        func_names = [t.value[:-1].upper() for t in tokens if t.type == "FUNC" and t.subtype == "OPEN"]
        operands = [t.value for t in tokens
                    if t.type == "OPERAND" and t.subtype == "RANGE" and CELL_OPERAND_RE.fullmatch(t.value)]

    for func in func_names:
        if func not in info.functions:
            info.functions.append(func)

    for ref in operands:
        if ":" in ref:
            if ref not in info.range_refs:
                info.range_refs.append(ref)
        elif ref not in info.cell_refs:
            info.cell_refs.append(ref)

    # Categorize
    agg_funcs = {"SUM", "AVERAGE", "COUNT", "COUNTA", "MAX", "MIN", "MEDIAN", "STDEV", "VAR"}
    lookup_funcs = {"VLOOKUP", "HLOOKUP", "INDEX", "MATCH", "XLOOKUP", "LOOKUP"}
    cond_funcs = {"IF", "IFS", "SWITCH", "CHOOSE"}

    info.has_aggregation = any(f in agg_funcs for f in info.functions)
    info.has_lookup = any(f in lookup_funcs for f in info.functions)
    info.has_conditional = any(f in cond_funcs for f in info.functions)

    return info


def compare_formulas(old_formula: str | None, new_formula: str | None) -> FormulaChange | None:
    """Compare two formulas and return details about what changed.

    Returns None if both formulas are None or identical.
    """
    old = old_formula or ""
    new = new_formula or ""

    if old == new:
        return None

    # Handle None cases
    if not old and not new:
        return None
    if not old or not new:
        # One is empty, other isn't - this is a formula added/removed
        change = FormulaChange(old_formula=old, new_formula=new)
        if old:
            change.functions_removed = parse_formula(old).functions
            change.refs_removed = parse_formula(old).cell_refs + parse_formula(old).range_refs
        if new:
            change.functions_added = parse_formula(new).functions
            change.refs_added = parse_formula(new).cell_refs + parse_formula(new).range_refs
        change.is_structural = True
        return change

    old_info = parse_formula(old)
    new_info = parse_formula(new)

    change = FormulaChange(old_formula=old, new_formula=new)

    # Functions diff
    old_funcs = set(old_info.functions)
    new_funcs = set(new_info.functions)
    change.functions_added = sorted(new_funcs - old_funcs)
    change.functions_removed = sorted(old_funcs - new_funcs)
    change.functions_changed = sorted(old_funcs & new_funcs)  # same function, might have different args

    # Cell refs diff
    old_refs = set(old_info.cell_refs + old_info.range_refs)
    new_refs = set(new_info.cell_refs + new_info.range_refs)
    change.refs_added = sorted(new_refs - old_refs)
    change.refs_removed = sorted(old_refs - new_refs)
    change.refs_changed = sorted(old_refs & new_refs)

    # Range changed?
    if set(old_info.range_refs) != set(new_info.range_refs):
        change.range_changed = True

    # Structural change: different functions or different refs
    if change.functions_added or change.functions_removed or change.refs_added or change.refs_removed:
        change.is_structural = True

    # Also check if normalized formulas differ (catches arg changes within same function)
    if old_info.normalized() != new_info.normalized():
        change.is_structural = True

    return change


def formula_changed_but_value_same(old_formula: str | None, new_formula: str | None,
                                   old_value: Any, new_value: Any) -> bool:
    """Check if formula changed but value stayed the same."""
    if old_formula == new_formula:
        return False
    if old_formula is None or new_formula is None:
        return False
    # Compare values (handle None, numbers, strings)
    if old_value is None and new_value is None:
        return True
    if old_value is None or new_value is None:
        return False
    if isinstance(old_value, (int, float)) and isinstance(new_value, (int, float)):
        return abs(old_value - new_value) < 1e-9
    return str(old_value) == str(new_value)


def value_changed_but_formula_same(old_formula: str | None, new_formula: str | None,
                                   old_value: Any, new_value: Any) -> bool:
    """Check if value changed but formula stayed the same."""
    if old_formula != new_formula:
        return False
    if old_value is None or new_value is None:
        return old_value != new_value
    if isinstance(old_value, (int, float)) and isinstance(new_value, (int, float)):
        return abs(old_value - new_value) >= 1e-9
    return str(old_value) != str(new_value)


def extract_dependencies(formula: str) -> list[str]:
    """Extract cell references that a formula depends on."""
    if not formula or not formula.startswith("="):
        return []
    info = parse_formula(formula)
    return info.cell_refs + info.range_refs


def summarize_formula_change(change: FormulaChange) -> str:
    """Generate a human-readable summary of a formula change."""
    parts = []

    if change.functions_added:
        parts.append(f"Added functions: {', '.join(change.functions_added)}")
    if change.functions_removed:
        parts.append(f"Removed functions: {', '.join(change.functions_removed)}")
    if change.refs_added:
        parts.append(f"New references: {', '.join(change.refs_added)}")
    if change.refs_removed:
        parts.append(f"Removed references: {', '.join(change.refs_removed)}")
    if change.range_changed:
        parts.append("Range changed")
    if not parts:
        parts.append("Formula modified (same functions/refs)")

    return "; ".join(parts)
