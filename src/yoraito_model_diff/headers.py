"""Header-row detection and label normalisation.

A financial model rarely starts with its column headers: there is a title, a currency note, a blank line,
then the header row. Aligning two versions by column therefore needs to know *which row* is the header,
and needs header text compared in a forgiving way ("Revenue", "revenue ", "REVENUE:" are the same label).

The scoring approach is ported from the header detector in the sibling ``endgame`` project
(``agent-runner/app/agent/header_detector.py``, engines 1 and 6): a content scorer (all-text, unique,
vocabulary hits, no preamble words, short) fused with structural facts (bold row, filled row). What was
deliberately left out, and why:

* the pandas / DuckDB / agate / petl engines for CSV: they re-score the same candidate rows through the same
  scorer, and would add heavy dependencies for no independent signal here;
* the LLM tie-break: this tool's AI is off by default and audited, and header detection feeds the alignment
  engine, so it must be deterministic and reproducible;
* merged-cell / defined-table / freeze-pane signals: the parser streams workbooks in read-only mode, which
  does not expose them.

Adaptations for models (as opposed to accounting exports): a row of *periods* (years such as 2024, 2025, or
month-end dates) is a header even though its cells are numeric, formula cells never count as text, and a
header must have data under it. When nothing scores confidently no header is reported, and alignment falls
back to its previous behaviour: a wrong header is worse than none.
"""
from __future__ import annotations

import functools
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from yoraito_model_diff.parser import Sheet

MAX_SCAN_ROWS = 25          # a header further down than this is not a header of the sheet's main table
MIN_CONFIDENT_SCORE = 6.0   # below this no header is reported (calibrated on tests/test_headers.py)
MIN_MARGIN = 0.5            # the best row must beat the runner-up by this much, else it is ambiguous


# ---------------------------------------------------------------------------------------------- vocabulary

HEADER_VOCAB: frozenset[str] = frozenset({
    # general
    "id", "name", "date", "amount", "total", "subtotal", "sub total", "discount", "tax", "fee", "price",
    "quantity", "qty", "rate", "balance", "credit", "debit", "notes", "note", "comment", "description",
    "value", "score", "rank", "type", "status", "method", "category", "source", "target", "currency",
    "unit", "units", "count", "sum",
    # accounting
    "account", "accounts", "vendor", "customer", "invoice", "bill", "payment", "deposit", "journal", "entry",
    "memo", "class", "location", "department", "transaction", "number", "ref", "reference", "posting",
    "cleared", "reconciled", "split", "adjustment", "beginning", "ending", "opening", "closing", "net",
    "gross", "ytd", "mtd", "qtd",
    # banking
    "withdrawal", "check", "cheque", "ach", "wire", "routing", "bank", "particulars", "narration", "voucher",
    # people / payroll
    "employee", "payroll", "hours", "salary", "wage", "commission", "first", "last", "email", "phone",
    "company", "position", "role",
    # inventory / statements
    "sku", "product", "item", "inventory", "cost", "asset", "liability", "equity", "revenue", "expense",
    "income",
    # contact
    "address", "city", "state", "zip", "country",
    # orders
    "order", "tracking", "shipped", "delivered", "ship", "shipping", "paid", "confirmation", "coupon",
    "variant",
    # time
    "created", "updated", "modified", "asof", "as of", "from", "to", "start", "end", "begin", "stop", "min",
    "max", "avg", "mean",
    # financial-model additions (not in the source detector)
    "year", "quarter", "month", "period", "fy", "actual", "actuals", "budget", "forecast", "plan",
    "variance", "scenario", "assumption", "assumptions", "metric", "line item", "driver",
})

# Words that mark a row as report metadata rather than a header.
PREAMBLE_TOKENS: frozenset[str] = frozenset({
    "report", "generated", "downloaded", "printed", "as of", "asof", "prepared", "page", "to update",
    "dashboard", "title", "subtotal", "total",
})
# ("period" is in the source's list; it is a legitimate model header here, so it is not treated as preamble.)


def normalize_token(value: Any) -> str:
    """Case-folded text with punctuation and symbols turned into single spaces.

    Unicode-aware: letters, combining marks and digits of any script are kept (the source detector kept only
    ``a-z0-9``, which erased Japanese or Hindi labels and turned "Café" into "caf"). NFKC folds full-width
    forms and ligatures ("Ｒｅｖｅｎｕｅ" == "revenue").
    """
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    text = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text)
    return " ".join(text.split())


def normalize_label(value: Any) -> str | None:
    """The key two versions' labels are compared by; ``None`` when the cell is not a usable label.

    "Net Income", "net income:" and "NET  INCOME " are one label; 2024, 2024.0 and "FY 2024" are not
    conflated with each other but 2024 and 2024.0 are. Formulas and empty cells have no label.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    key = normalize_token(value)
    return key or None


# ---------------------------------------------------------------------------------------------- cell kinds

_DATE_FORMATS = (
    "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y", "%d/%m/%Y", "%m-%d-%Y", "%d-%m-%Y",
    "%Y/%m/%d", "%d-%b-%Y", "%b %d, %Y", "%d %b %Y",
)


@functools.lru_cache(maxsize=8192)
def _classify_text(text: str) -> str:
    text = text.strip()
    if not text or text.lower() in ("nan", "none", "null"):
        return "empty"
    try:
        float(text.replace(",", "").replace("$", "").replace("%", ""))
        return "numeric"
    except ValueError:
        pass
    # Only short strings containing a digit can be dates: skips 11 failing strptime calls per ordinary label.
    if len(text) <= 32 and any(ch.isdigit() for ch in text):
        for fmt in _DATE_FORMATS:
            try:
                datetime.strptime(text, fmt)
                return "datetime"
            except ValueError:
                continue
    return "string"


def _classify(value: Any) -> str:
    """'empty' | 'string' | 'numeric' | 'datetime' | 'bool'."""
    if value is None:
        return "empty"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "empty" if isinstance(value, float) and math.isnan(value) else "numeric"
    if isinstance(value, (datetime, date)):
        return "datetime"
    return _classify_text(value if isinstance(value, str) else str(value))


def _as_year(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and float(value).is_integer() and 1900 <= int(value) <= 2100:
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"(19|20)\d{2}", value.strip()):
        return int(value.strip())
    return None


def _period_key(value: Any) -> tuple[str, int] | None:
    """A sort key if the cell is a period label (a year, or a date), else None."""
    year = _as_year(value)
    if year is not None:
        return ("y", year)
    if isinstance(value, (datetime, date)):
        return ("d", value.toordinal())
    return None


def _treat_periods_as_text(values: list[Any]) -> list[Any]:
    """A row such as ``Account | 2024 | 2025 | 2026`` is a header: the period cells are labels, not data.

    Only a strictly increasing run of years (or of dates) counts, and only when it makes up at least half of
    the row, so a data row holding two unrelated dates is left alone.
    """
    present = [i for i, v in enumerate(values) if _classify(v) != "empty"]
    keyed = [(i, _period_key(values[i])) for i in present]
    periods = [(i, k) for i, k in keyed if k is not None]
    if len(periods) < 2 or len(periods) < 0.5 * len(present):
        return values
    if any(a[1][0] != b[1][0] or a[1][1] >= b[1][1] for a, b in zip(periods, periods[1:])):
        return values
    out = list(values)
    for i, _ in periods:
        out[i] = f"period {values[i]}"
    return out


# ---------------------------------------------------------------------------------------------- scorer

@dataclass(frozen=True)
class RowAnalysis:
    score: float        # content score, higher = more header-like
    all_text: bool      # every non-empty cell is a label (periods counted as labels)
    vocab_hits: int     # cells that use a known header word
    periods: bool       # the row holds a run of periods (years / dates)


def analyse_row(values: list[Any]) -> RowAnalysis:
    """Score one row's likelihood of being a header from its content alone.

    The score is ported from the source detector's ``multi_signal_scorer``; see the module docstring for what
    differs. ``all_text`` / ``vocab_hits`` / ``periods`` are what ``detect_header`` uses to decide whether the
    row is *eligible* and has *evidence*, rather than leaving it to the score alone.
    """
    converted = _treat_periods_as_text(values)
    periods = converted is not values
    values = converted
    non_null = [v for v in values if _classify(v) != "empty"]
    if len(non_null) < 2:
        return RowAnalysis(-1.0, False, 0, False)
    n = len(non_null)
    score = 0.0

    cats = [_classify(v) for v in non_null]
    str_count = sum(1 for c in cats if c == "string")
    if str_count == n:
        score += 5.0
    elif str_count >= n * 0.8:
        score += 2.0
    else:
        score -= 6.0 * ((n - str_count) / n)

    norm_values = [t for t in (normalize_token(v) for v in non_null) if t]
    if norm_values and len(set(norm_values)) == len(norm_values):
        score += 3.0
    elif norm_values:
        score -= 4.0 * (len(norm_values) - len(set(norm_values)))  # repeats are data, not headers

    vocab_hits = real = 0
    for value in non_null:
        tok = normalize_token(value)
        if not tok or tok.startswith("unnamed"):
            continue
        real += 1
        if tok in HEADER_VOCAB or any(part in HEADER_VOCAB for part in tok.split()):
            vocab_hits += 1
    if real == 0:
        return RowAnalysis(-5.0, False, 0, periods)
    score += 8.0 * (vocab_hits / real)
    unnamed_ratio = (n - real) / n
    if unnamed_ratio > 0.3:
        score -= 5.0 * unnamed_ratio

    preamble = 0.0
    for value in non_null:
        tok = normalize_token(value)
        if not tok:
            continue
        if tok in PREAMBLE_TOKENS:
            preamble += 1
        elif any(p in tok for p in PREAMBLE_TOKENS):
            preamble += 0.5
    if preamble:
        score -= 4.0 * min(preamble / n, 1.0)

    lengths = [len(str(v).strip()) for v in non_null]
    if max(lengths) > 80:
        score -= 3.0
    if max(lengths) <= 40:
        score += 1.0
    if all(0 < len(str(v).strip()) <= 40 and "," not in str(v) and ";" not in str(v) and "  " not in str(v)
           for v in non_null):
        score += 1.5
    return RowAnalysis(score, str_count == n, vocab_hits, periods)


def score_row(values: list[Any]) -> float:
    """The content score alone (see ``analyse_row``)."""
    return analyse_row(values).score


# ---------------------------------------------------------------------------------------------- sheet level

@dataclass(frozen=True)
class HeaderInfo:
    row: int                  # 1-based sheet row of the header
    score: float
    labels: dict[int, str]    # column index -> normalised label, for the non-empty header cells


def _row_values(sheet: "Sheet", rows: dict[int, dict[int, Any]], row: int) -> list[Any]:
    return [rows[row][c] for c in sorted(rows[row])]


def _collect_rows(sheet: "Sheet") -> dict[int, dict[int, Any]]:
    """{row: {col: value}} for the scanned rows. A formula counts as its saved value, or as a number."""
    rows: dict[int, dict[int, Any]] = {}
    for cell in sheet.cells.values():
        r, c = cell.rc
        if r > MAX_SCAN_ROWS + 1:  # one extra row so the last scanned row can still have data below it
            continue
        value: Any = cell.value
        if cell.formula:
            value = cell.cached_value if cell.cached_value is not None else 0
        rows.setdefault(r, {})[c] = value
    return rows


def _data_below(rows: dict[int, dict[int, Any]], row: int, lookahead: int = 3) -> bool:
    """A text row directly over numbers or dates is a header, whatever words it uses (type contrast)."""
    following = [r for r in sorted(rows) if r > row][:lookahead]
    return any(_classify(v) in ("numeric", "datetime") for r in following for v in rows[r].values())


def detect_header(sheet: "Sheet") -> HeaderInfo | None:
    """The header row of a sheet's main table, or ``None`` when there is no confident answer."""
    rows = _collect_rows(sheet)
    if len(rows) < 2:
        return None
    style = sheet.row_style
    last_row = max(rows)
    scored: list[tuple[float, int]] = []
    for r in sorted(rows):
        if r > MAX_SCAN_ROWS or r == last_row:  # a header needs data under it, within the scanned block
            continue
        analysis = analyse_row(_row_values(sheet, rows, r))
        bold, fill = style.get(r, (False, False))
        # In a model a header is text (periods aside): a row with a number in it is data. And a row of
        # unrelated words with nothing to mark it as a header (no known header word, no period run, not
        # bold, not filled, and no numbers or dates directly under it) is not trusted either.
        if not analysis.all_text:
            continue
        if not (analysis.vocab_hits or analysis.periods or bold or fill or _data_below(rows, r)):
            continue
        scored.append((analysis.score + (2.0 if bold else 0.0) + (2.0 if fill else 0.0), r))
    if not scored:
        return None
    scored.sort(key=lambda s: (-s[0], s[1]))      # best first; on a tie the earlier row
    best_score, best_row = scored[0]
    if best_score < MIN_CONFIDENT_SCORE:
        return None
    # An exact tie goes to the earlier row (headers sit at the top of their block); a near miss is ambiguous.
    if len(scored) > 1 and 0 < best_score - scored[1][0] < MIN_MARGIN:
        return None
    labels = {}
    for c, value in rows[best_row].items():
        key = normalize_label(value)
        if key is not None:
            labels[c] = key
    if len(labels) < 2:
        return None
    return HeaderInfo(row=best_row, score=best_score, labels=labels)


def sheet_header(sheet: "Sheet") -> HeaderInfo | None:
    """Detect once per sheet and remember the answer on the sheet (``None`` is remembered too)."""
    if not sheet.header_done:
        sheet.header = detect_header(sheet)
        sheet.header_done = True
    return sheet.header
