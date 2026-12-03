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


# ---------------------------------------------------------------------------
# Relative (R1C1) form: lets two formulas be compared independent of where they sit
# ---------------------------------------------------------------------------
#
# ``to_r1c1("=B6*1.01", row=7, col=3)`` -> "=R[-1]C[-1]*1.01". A formula that merely moved (or was copied
# to another row) has the same relative form. When a ``mapper`` is given, every referenced cell is first
# mapped through the row/column alignment into the *other* file's coordinates, so a SUM range that Excel
# stretched because a row was inserted inside it compares equal too.
#
# Two implementations that must agree (a hypothesis test checks it, and checks both against openpyxl's
# Translator): a regex fast path (about 4 microseconds per formula) for ordinary formulas, and a
# Tokenizer path for anything with quotes, external links or whole-row/column references.

_REF_BODY = (
    r"(?P<sheet>[A-Za-z_][A-Za-z0-9_.]*!)?"
    r"(?P<c1d>\$?)(?P<c1>[A-Za-z]{1,3})(?P<r1d>\$?)(?P<r1>\d{1,7})"
    r"(?::(?P<c2d>\$?)(?P<c2>[A-Za-z]{1,3})(?P<r2d>\$?)(?P<r2>\d{1,7}))?"
)
_FAST_REF = re.compile(r"(?<![A-Za-z0-9_.])" + _REF_BODY + r"(?![A-Za-z0-9_(!])")
_NEEDS_TOKENIZER = re.compile(
    r"""['"\[]"""
    r"""|(?<![A-Za-z0-9_.])\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}(?![A-Za-z0-9_(!])"""
    r"""|(?<![A-Za-z0-9_.:])\$?\d+:\$?\d+(?![A-Za-z0-9_(!.])"""
)
_WS = re.compile(r"\s+")
_ENDPOINT = re.compile(r"^(\$?)([A-Za-z]{1,3})?(\$?)(\d{1,7})?$")


_COL_NUMBERS: dict[str, int] = {}


def _col_number(letters: str) -> int:
    n = _COL_NUMBERS.get(letters)
    if n is None:
        n = 0
        for ch in letters.upper():
            n = n * 26 + (ord(ch) - 64)
        _COL_NUMBERS[letters] = n
    return n


def _rel(delta: int, letter: str) -> str:
    return f"{letter}[{delta}]" if delta else letter


def _axis(number: int, absolute: bool, here: int, letter: str) -> str:
    return f"{letter}{number}" if absolute else _rel(number - here, letter)


def _cell_r1c1(c_abs: str, c: str, r_abs: str, r: str, row: int, col: int, mapper, sheet) -> str:
    r_i, c_i = int(r), _col_number(c)
    if mapper is not None:
        r_i, c_i = mapper.map_cell(sheet, r_i, c_i)
    return _axis(r_i, bool(r_abs), row, "R") + _axis(c_i, bool(c_abs), col, "C")


def _quote_sheet(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", name) else "'" + name.replace("'", "''") + "'"


def _split_sheet_prefix(operand: str) -> tuple[str | None, str]:
    """'Sheet!A1' / "'My Sheet'!A1:B2" -> (sheet name or None, address part)."""
    if operand.startswith("'"):
        i = 1
        while i < len(operand):
            if operand[i] == "'":
                if i + 1 < len(operand) and operand[i + 1] == "'":
                    i += 2
                    continue
                break
            i += 1
        if i + 1 < len(operand) and operand[i + 1] == "!":
            return operand[1:i].replace("''", "'"), operand[i + 2:]
        return None, operand
    if "!" in operand:
        sheet, rest = operand.split("!", 1)
        return sheet, rest
    return None, operand


def _convert_operand(operand: str, row: int, col: int, mapper, current_sheet: str | None) -> str:
    """One reference operand (A1, A1:B2, A:A, 2:3, Sheet!A1, a name) in relative form."""
    sheet_a, address = _split_sheet_prefix(operand)
    lookup_sheet = sheet_a if sheet_a is not None else current_sheet
    ends = address.split(":")
    if len(ends) > 2:
        return operand.upper()
    parsed = []
    for end in ends:
        end = end.split("!")[-1]  # tolerate Sheet1!A1:Sheet1!B2
        m = _ENDPOINT.match(end)
        if not m or not (m.group(2) or m.group(4)):
            return operand.upper()  # a defined name: nothing to convert
        parsed.append(m.groups())
    pieces = []
    for c_abs, c, r_abs, r in parsed:
        if c and r:
            pieces.append(_cell_r1c1(c_abs, c, r_abs, r, row, col, mapper, lookup_sheet))
        elif c:  # whole column  (A:A)
            c_i = _col_number(c)
            if mapper is not None:
                c_i = mapper.map_cell(lookup_sheet, 1, c_i)[1]
            pieces.append(_axis(c_i, bool(c_abs), col, "C"))
        else:  # whole row  (2:3)
            r_i = int(r)
            if mapper is not None:
                r_i = mapper.map_cell(lookup_sheet, r_i, 1)[0]
            pieces.append(_axis(r_i, bool(c_abs or r_abs), row, "R"))  # '$2' is read as c_abs by the pattern
    body = ":".join(pieces)
    if sheet_a is None:
        return body
    shown = mapper.map_sheet(sheet_a) if mapper is not None else sheet_a
    return _quote_sheet(shown).upper() + "!" + body


def _r1c1_fast(formula: str, row: int, col: int, mapper, current_sheet: str | None) -> str:
    text = _WS.sub("", formula) if _WS.search(formula) else formula

    def sub(m: re.Match) -> str:
        sheet_a, c1d, c1, r1d, r1, c2d, c2, r2d, r2 = m.groups()
        lookup = current_sheet
        out = ""
        if sheet_a:
            sheet_a = sheet_a[:-1]
            lookup = sheet_a
            shown = mapper.map_sheet(sheet_a) if mapper is not None else sheet_a
            out = _quote_sheet(shown) + "!"
        r_i, c_i = int(r1), _col_number(c1)
        if mapper is not None:
            r_i, c_i = mapper.map_cell(lookup, r_i, c_i)
        out += (f"R{r_i}" if r1d else _rel(r_i - row, "R")) + (f"C{c_i}" if c1d else _rel(c_i - col, "C"))
        if c2:
            r_i, c_i = int(r2), _col_number(c2)
            if mapper is not None:
                r_i, c_i = mapper.map_cell(lookup, r_i, c_i)
            out += ":" + ((f"R{r_i}" if r2d else _rel(r_i - row, "R"))
                          + (f"C{c_i}" if c2d else _rel(c_i - col, "C")))
        return out
    return _FAST_REF.sub(sub, text).upper()


def _r1c1_tokenized(formula: str, row: int, col: int, mapper, current_sheet: str | None) -> str:
    try:
        tokens = Tokenizer(formula).items
    except TokenizerError:
        return _WS.sub("", formula).upper()
    out = []
    for tok in tokens:
        if tok.type == "WHITE-SPACE":
            continue
        if tok.type == "OPERAND" and tok.subtype == "RANGE":
            out.append(_convert_operand(tok.value, row, col, mapper, current_sheet))
        elif tok.type == "OPERAND" and tok.subtype == "TEXT":
            out.append(tok.value)  # string literals are compared exactly
        else:
            out.append(tok.value.upper())
    return "=" + "".join(out)


def to_r1c1(formula: str | None, row: int, col: int, mapper=None, sheet: str | None = None) -> str:
    """Relative-form text of a formula at (row, col); see the section comment above."""
    if not formula or not formula.startswith("="):
        return formula or ""
    if "'" in formula or '"' in formula or "[" in formula or (":" in formula and _NEEDS_TOKENIZER.search(formula)):
        return _r1c1_tokenized(formula, row, col, mapper, sheet)
    return _r1c1_fast(formula, row, col, mapper, sheet)


def formulas_equivalent(formula_a: str | None, row_a: int, col_a: int, sheet_a: str | None,
                        formula_b: str | None, row_b: int, col_b: int, mapper=None) -> bool:
    """True if formula A (at its place in file A) means the same as formula B (at its place in file B).

    A's references are mapped through the alignment into B's coordinates and both are compared in relative
    form, so a formula that only moved, or that Excel adjusted for an inserted row/column, is not a change.
    """
    if formula_a is None or formula_b is None:
        return formula_a == formula_b
    if mapper is None:
        # no alignment: a pure move/copy is the same relative formula at each cell's own place
        return formula_a == formula_b or to_r1c1(formula_a, row_a, col_a) == to_r1c1(formula_b, row_b, col_b)
    # With an alignment, A's references are first mapped into B's coordinates, then everything is
    # expressed relative to where the cell now sits in B.
    return to_r1c1(formula_a, row_b, col_b, mapper, sheet_a) == to_r1c1(formula_b, row_b, col_b)
