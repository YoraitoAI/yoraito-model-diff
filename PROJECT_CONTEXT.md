# PROJECT_CONTEXT.md — yoraito-model-diff

Factual snapshot of the repository for engineers and AI assistants joining the project.

> **Start here for the current picture:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) (goal, flow, what the reviewer sees, what happens after, limits). This file is the long factual snapshot; the "Latest" block in §1 lists what changed after Phase 8.

- **Describes:** branch `phase-1/release-hygiene` carrying roadmap Phases 1–6 (commits `876b027`–`e8a8ff5` plus later phase commits). `main` is still at `b37b38d`; where these branches change behaviour, the old behaviour is noted as "on `main`". The `testing/` sample folder is committed. Sections below were written as a Phase 1 snapshot; later-phase notes are appended in §1 and the affected sections are updated in place (a stale section that still describes Phase 1 is labelled so).
- **Method:** every source file was read; behaviour marked **(verified)** was run during the investigation on Windows 11, Python 3.13.13; behaviour marked **(not verified)** was read in code only. Numbers in §12 and §15 were measured, not estimated, unless labelled "estimate".
- **No secrets, keys or client data are included.** The repo contains none; test files are synthetic.

---

## 1. Purpose and current status

**What it is:** "Git for Excel" — a local Python tool that compares two versions of an Excel/CSV financial model and reports which cells, formulas, sheets and named ranges changed; optionally estimates downstream impact, asks an LLM to summarise, exports reports, and keeps a local version history. Target users (from `MARKETING.md`): PE/VC finance teams, auditors, FP&A, Excel power users. Licence: MIT.

**Origin:** built in numbered "slices" (git history, 26 commits, `PLAN.md`): 0 foundation → 1 parser → 2 diff → 3 formulas → 4 impact/shifts → 5 AI → 6 reports → 7 versions → 8 MCP → 9 Google Sheets → 10 polish → 11 web app → 12–13 add-ins → "production polish" commits. Version string `0.1.0.dev0`.

| Area | Status | Evidence |
|---|---|---|
| Parse `.xlsx` and `.csv` → compare → console/Markdown/HTML/JSON report | **Works end to end (verified)** | CLI and web run on `testing/model_v1.xlsx` vs `model_v2.xlsx`; 133 tests pass |
| Web UI (upload two files, table, filter, export MD/HTML/JSON) | **Works (verified)** | Manual browser test + `tests/test_web.py`, `tests/test_regressions.py` |
| Formula analysis, impact analysis (CLI `--formulas`, `--impact`, `/api/impact`) | **Works, structural only (verified)** | No recalculation; see §6 |
| Version history (save / history / vdiff / rollback / branch) | **Works at the DB level (tests)**; rollback does **not** restore the file | `tests/test_version.py`, §10 |
| AI summary | **Plumbing works (verified)** with a local Ollama model; cloud paths **(not verified live)** | §7 |
| Named ranges | Works for defined names (workbook and, on this branch, sheet scope) | `tests/test_parser.py`, `test_regressions.py` |
| Row/column insertion detection | **Phase 4: real alignment** — inserts/deletes/moves detected as structural events that drive the cell diff; formulas compared in relative R1C1 form so a moved formula is not a "change" | §4.7 |
| Classify / group / rank / check | **Phase 5: done** — every change carries a `reason` and impact-based `severity`; `groups` (rows with several edits, single edits, structural events) ranked high-first; checks flag `#REF!` formulas, formulas reading blank new lines, and formula edits that did not move the value | §4.8 |
  | Review workflow + signed reports | **Phase 6: done** — decisions per change/group in a local DuckDB, HMAC-SHA256 sign-off and verify (tamper evidence), JSON review packages for export/import; CLI `review …` commands | §4.9 |
  | AI summaries | **Phase 8: off by default and audited** — a provider must be configured with `YORAITO_AI_*` (a running Ollama alone never enables AI); the reply is audited against the diff (citations checked, unknown numbers flagged); `/api/ai-summary` returns the exact payload; local-server probe cached per session | §7 |
  | New web UI (React, from designs) | **Phase 7: done** — `webui/` React+TS+Vite build served from `web/static/dist` (committed; `npm run build` to rebuild); review screens per `docs/design/*.png`; review API endpoints; TanStack/Radix deliberately not adopted | §8.1 |
  | Header mapper | **Done (post-Phase 8)** — `headers.py` finds each sheet's header row (ported from the endgame detector, deterministic, no LLM); columns are matched by normalised header labels (case, spacing, punctuation, any script); the report has a `headers` section | `tests/test_headers.py` |
  | Review completeness | **Done (post-Phase 8)** — sheet added/removed/renamed are review items (with a content preview); sign-off, in the UI and in `review.py`, needs a decision on every item, not only changed cells; `Changes found` reconciles with the visible list | `tests/test_review_coverage.py` |
| PDF export | Report tests pass with `reportlab` 5.1 in a clean env (PDF *content* not inspected); returns a clear `feature_unavailable` error if `reportlab` is missing | `report.generate_pdf` |
| MCP server (7 tools) | **Works (verified, Phase 1)**: clean env with `mcp` 2.3.0, all 7 MCP tests pass; import path `mcp.server.mcpserver.MCPServer` is correct for `mcp` 2.x only (the bound was `>=1.0`, now `>=2.0`) | §8 |
| Google Sheets diff | Public path: CSV parsing unit-tested only, **network path not exercised**; authenticated path needs undeclared-by-default `gspread` | §8 |
| One-file `.exe` for non-developers | **Built and verified on Windows**: PyInstaller 6.19 on Python 3.12, 47 MB; run from an unrelated folder it serves the UI, diffs, reviews and exports PDF/MD/HTML/JSON, and passes the browser flow; launcher tests in `tests/test_installer_entry.py`. Built and smoke-tested in CI by `release.yml` on a version tag (**that workflow has not run on GitHub yet**). Unsigned, so Windows SmartScreen warns. macOS/Linux builds not done | `docs/INSTALL_WINDOWS.md` |
| Excel add-in | **Does not work as shipped** | §8 |
| Google Sheets add-on (Apps Script) | **Cannot work as designed** | §8 |
| CI | **Workflow added (Phase 1)**: `.github/workflows/ci.yml`, 9 test legs + lockfile/licence job. Run locally on Windows for Python 3.11, 3.12, 3.13 (197 passed each); **the first run on GitHub (Linux/macOS legs) has not happened yet** | §13 |
| Releases | None (no tags/releases found in the repo) | — |

**Planned in docs but absent from the code** (`PLAN.md`, `MARKETING.md`): React + Tailwind UI, Tauri desktop wrapper, npm publish (`npx yoraito-model-diff`), `yoraito-core` shared dependency (storage/money/MCP scaffold), OAuth PKCE flow for Google, branch *merge*, chart metadata extraction, "store parsed models in DuckDB for lineage" (only done when a version is saved), Parquet storage, Microsoft AppSource / Google Workspace Marketplace publication, hosted page `yoraito.ai/model-diff`.

**TODO/FIXME comments:** none (grepped `.py/.js/.html/.gs/.md`). **GitHub issues:** not checkable from here (see §16).

**Phase 1 (this branch):** `defusedxml` and `mcp>=2.0` declared; `uv.lock`; CI + licence gate (`scripts/check_licenses.py`); `/docs`, `/redoc`, `/openapi.json` disabled; `credentials_path` removed (Sheets credentials only via `YORAITO_GOOGLE_CREDENTIALS`); typed safe errors (`errors.py`) and logging (`log.py`) instead of `str(e)`; shared parse limits (`limits.py`) for web, CLI and MCP; Google Sheets fetch gets a timeout and size cap; AI failures no longer echo provider text; 64 new tests (197 total).

**Phase 2:** one result schema (`schema.py`, pydantic) built only by `result.build_diff_report`; web, CLI, MCP and the library return the identical object; published JSON Schema regenerated by `scripts/export_schema.py`.

**Phase 3:** two-pass streaming read (formulas, then Excel's saved values via `data_only=True`); `Cell.cached_value`; `value_effects` list separates consequences of unchanged formulas from edits; saved-values completeness is reported in plain language.

**Phase 4 (this phase):** `shifted.py` (O(n²) LCS, informational) **replaced** by `align.py`: near-linear row/column alignment (difflib content match → label second pass → moved-block detection over identical-content runs formalised by a longest-increasing-subsequence → residual 1:1 pairing per gap), blank-row netting so a cleared row is not reported as delete+insert, merged contiguous segments → one structural event per inserted/deleted/moved run. The alignment drives the cell diff: cells inside inserted/deleted rows/columns are reported once as a structural event with a preview, not as per-cell added/removed. Formulas are compared in relative R1C1 form (`formula.to_r1c1`), with the workbook mapper remapping A's references into B's coordinates, so a formula that moved with its row/column is not a change but a genuinely re-targeted reference is. 239 tests pass; `scripts/benchmark.py` (20k rows × 20 cols, 10 edits + one inserted row built the way Excel adjusts formulas) gives exactly 10 changed cells + 1 row-inserted event, engine (align+diff) ≈ 12 s min-of-3, load-calibrated budget 15 s; parsing (~24 s for both files) is reported separately and remains the bigger cost.

**Phase 5:** every change carries `reason` and impact-based `severity`; `groups` (rows with several edits, single edits, structural events) ranked high-first; three checks (`ref_lost`, `ref_to_blank`, `value_unmoved`) reported per sheet; `summary.high_impact` and `summary.checks_failed`; `DiffResult.alignments` kept on the result.

**Phase 6:** review workflow (`review.py`, §4.9) — a local DuckDB store keeps the exact result object plus per-change decisions (deciding a group covers its members); sign-off writes an HMAC-SHA256 over report + decisions (tamper evidence, key kept locally or in the exported package); `verify` detects any later alteration; JSON packages move a review between stores; `DiffReport.review` is merged in from the store (null on fresh diffs). CLI `review start|list|show|decide|sign|verify|export|import`. 264 tests pass.

**Phase 7:** React + TypeScript + Vite UI in `webui/` (three screens from `docs/design/*.png`: start / review / sign-off), built output committed at `web/static/dist/` and served by `/` (legacy page as fallback; `/assets` mounted). New review endpoints over the Phase 6 store (`/api/review/start|list|{id}|{id}/decide|{id}/sign|{id}/verify|{id}/export`); the review id is the handle, no session state. TanStack/Radix deliberately not adopted (lists and cards only). 270 tests pass.

**Phase 8 (this phase):** AI hardening — AI is off unless `YORAITO_AI_PROVIDER` (or a deliberate `YORAITO_AI_API_KEY`/`YORAITO_AI_BASE_URL`) is set; the silent Ollama auto-probe is gone (`check_llm_available` still reports, cached per session via `YORAITO_AI_PROBE_TTL`). The system prompt demands cell citations per bullet and `audit_summary` marks what does not hold up (`[unverified]` citations, numbers absent from the prompt text). `/api/ai-summary` returns the exact payload. 281 tests pass.

**Latest (after Phase 8):** header mapper and normalised label matching; Unicode-safe labels; sheet renames survive row inserts/deletes (position-independent similarity); blank inserted/deleted lines are indexed where they are (no duplicate events); the React review screen matches the result schema (it crashed with React error #31 on any inserted row/column before); start-screen options that were not wired are disabled and labelled; review items cover changed cells, structural events and sheet-level changes, each shown with its sheet; `scripts/benchmark.py` fixed (it had been a syntax error since Phase 4); `scripts/make_realistic_models.py` generates a seeded five-sheet test pair with an answer key. 358 tests pass.

**Changes on `fix/security-installer-impact-ai-config` vs `main`** (so older notes/screenshots make sense): path-traversal fix, localhost-only host/origin checks, temp-dir cleanup, upload cap, XSS escaping, UTF-8 I/O; renamed-sheet detection and sheet changes counted in `total_changes`; range-aware impact analysis and tokenizer-based formula parsing; single AI config with installed-model detection; per-file version DB with transactional saves; `.xls` clear error; sheet-scoped named ranges; installer/entry-script/extras fixes; 26 regression tests (23 fail on `main`).

---

## 2. Tech stack

- **Language:** Python `>=3.11` (`pyproject.toml`); developed/tested on 3.13.13. Front end: plain HTML/CSS/JavaScript (no framework, no build step). Apps Script (`Code.gs`) and Office.js for add-ins.
- **Build backend:** `hatchling>=1.24`. **Lockfile:** `uv.lock` (64 packages, hashes included; Phase 1) — CI installs with `uv sync --locked --all-extras` and checks `uv lock --check`. `pyproject.toml` still declares lower bounds only.
- **Packaging of pytest config:** `[tool.pytest.ini_options] testpaths = ["tests"]`.

| Dependency | Declared in | Min version | Installed here | Licence | Used for |
|---|---|---|---|---|---|
| openpyxl | base | 3.1 | 3.1.5 | MIT | read `.xlsx` |
| duckdb | base | 1.0 | 1.5.3 | MIT | version history |
| mcp | base | **2.0** | 2.3.0 | MIT | MCP server |
| fastapi | extra `web` | 0.110 | 0.136.1 | MIT | web server |
| uvicorn | extra `web` | 0.27 | 0.47.0 | BSD-3-Clause | ASGI server |
| python-multipart | extra `web` | 0.0.9 | 0.0.32 | Apache-2.0 | file uploads |
| reportlab | extras `web`, `pdf`, `all` | 4.0 | 5.1.0 | BSD | PDF export |
| openai | extra `ai` | 1.0 | 2.38.0 | Apache-2.0 | OpenAI-compatible LLMs incl. Ollama |
| anthropic | extra `ai` | 0.40 | 0.116.0 | MIT | Anthropic LLM |
| gspread | extra `sheets` | 6.0 | 6.2.1 | MIT | authenticated Google Sheets |
| google-auth | extra `sheets` | 2.0 | 2.55.2 | Apache-2.0 | service-account credentials |
| pytest, pytest-asyncio, httpx | extra/group `dev` | 8 / 0.23 / 0.27 | 9.1.1 / 1.4.0 / 0.28.1 | MIT / Apache-2.0 / BSD-3 | tests (`TestClient` needs httpx) |
| et_xmlfile (transitive of openpyxl) | — | — | 2.0.0 | MIT | |
| starlette, pydantic (transitive of fastapi) | — | — | 1.0.0 / 2.13.4 | BSD-3 / MIT | |
| defusedxml | base (**declared in Phase 1**) | 0.7.1 | 0.7.1 | PSF | XML-attack protection; openpyxl uses it automatically when installed (§11) |

"Installed" shows what the lockfile resolves today (clean environment); all licences were read from installed package metadata. `scripts/check_licenses.py` audits every installed package in CI: no GPL/AGPL/unknown; the one reviewed exception is `certifi` (MPL-2.0, unmodified transitive dependency).

`pandas` was declared on `main` but never imported; removed on this branch.

Extras: `ai`, `pdf`, `sheets`, `web`, `dev` (= web + pytest, pytest-asyncio, httpx), `all` (= web + ai + pdf + sheets). `httpx` is needed by FastAPI's `TestClient`.

---

## 3. File tree

```
.
├── README.md                  user docs (updated on this branch with limitations)
├── PLAN.md                    original slice plan + intended architecture (partly aspirational)
├── MARKETING.md               market research, positioning, GTM
├── DEMO_VIDEO_SCRIPT.md       2-minute demo script
├── ADMIN_GUIDE.md             ops notes for ANOTHER product (yoraito-sync); not used by this code
├── LICENSE                    MIT
├── PROJECT_CONTEXT.md         this file
├── pyproject.toml             package metadata, scripts, extras
├── uv.lock                    locked dependency versions (Phase 1)
├── .github/workflows/ci.yml   CI: lockfile + licence job, 3 OS x 3 Python test matrix (Phase 1)
├── scripts/check_licenses.py  fails on GPL/AGPL/unknown licences (Phase 1)
├── build_installer.py         PyInstaller build driver
├── installer_entry.py         entry script bundled by PyInstaller (starts web app, opens browser)
├── install.sh / install.bat   venv + pip installers (expect the package on PyPI)
├── src/yoraito_model_diff/
│   ├── errors.py        typed errors with user-safe messages and stable codes (Phase 1)
│   ├── limits.py        file/zip/cell/time limits + cooperative deadline (Phase 1)
│   ├── log.py           logging setup (Phase 1)
│   ├── parser.py        xlsx/csv → Model dataclasses (enforces limits)
│   ├── diff.py          (229) Model×Model → DiffResult; sheet matching, rename heuristic
│   ├── formula.py       (238) formula tokenising, reference/function extraction, formula comparison
│   ├── impact.py        (309) DependencyGraph, range/sheet/name resolution, BFS dependents
│   ├── align.py          row/column alignment: structural events + WorkbookMapper (Phase 4)
│   ├── ai_summary.py    (126) prompt + summary text builder; non-AI fallback
│   ├── llm.py           (179) the only LLM provider selection/clients
│   ├── report.py        (387) console, Markdown, HTML, JSON, PDF renderers
│   ├── version.py       (367) DuckDB version store
│   ├── gsheets.py       (195) Google Sheets → Model
│   ├── cli.py           (265) argparse CLI + hand-routed subcommands
│   ├── mcp_server.py    (327) 7 MCP tools
│   ├── __main__.py      `python -m yoraito_model_diff`
│   └── web/
│       ├── app.py       (315) FastAPI app, middleware, routes
│       └── static/      index.html (114), app.js (231), style.css (54)
├── tests/               15 files, 197 passing in a clean env incl. MCP
├── docs/design/         the three target screens (start, review, sign-off) for Phase 7
├── docs/plans/          one plan per phase (phase-1.md)
├── testing/             8 synthetic .xlsx pairs for manual browser testing (untracked)
├── addins/
│   ├── excel/           manifest.xml, excel-addin.html (prototype, broken)
│   └── googlesheets/    Code.gs (cannot work as designed)
├── docs/                index.html (landing page), netsuite-relay.html (belongs to yoraito-sync)
└── skills/              yoraito-model-diff.md (agent skill describing the MCP tools)
```

---

## 4. Diff engine

Pipeline: `parse_file` → `Model` → `diff_models` → `DiffResult`. All pure functions on dataclasses; no service layer.

### 4.1 Reading workbooks (`parser.py`)
- **Library:** openpyxl, **not streaming**: `openpyxl.load_workbook(path, data_only=False)` (no `read_only=True`) — the whole workbook is loaded in memory; two workbooks at once.
- **Formulas, not values:**
  ```python
  wb = openpyxl.load_workbook(path, data_only=False)
  ...
  value=cell.value,
  formula=cell.value if isinstance(cell.value, str) and cell.value.startswith("=") else None,
  ```
  Because `data_only=False`, **`cell.value` of a formula cell is the formula text**. Excel's cached results are never read, so the tool cannot report "Profit changed from X to Y"; a dependent cell whose own formula is unchanged is **not** listed as changed (this was demonstrated: changing `B3` costs does not list `B4 =B2-B3`).
- Empty cells (`value is None`) are skipped; the used range is `ws.iter_rows()`. Before loading, `limits.preflight_file` checks size, zip-bomb signals and declared sheet dimensions; while reading, a `CellCounter` and a `Deadline` (checked every 2,000 cells) enforce the cell and time limits (§11).
- Dispatch (`parse_file`): `.xlsx` → `parse_excel`; `.csv` → `parse_csv`; `.xls` → `ValueError("Legacy .xls files are not supported… Save As → .xlsx")`; anything else → `ValueError("Unsupported file format")`. `.xlsm/.xlsb` are therefore rejected; **VBA is never read or compared** (`keep_vba` unused).
- CSV (`parse_csv`): UTF-8-BOM-aware `csv.reader`, one sheet named `Sheet1`; **every value is a string** and formulas are **not** detected (`formula` stays `None`).
- Whole-file SHA-256 (`_file_hash`) is stored on the model.

### 4.2 Data model
```python
@dataclass
class Cell:   sheet: str; ref: str; value: Any; formula: str|None=None; number_format: str|None=None; is_merged: bool=False
@dataclass
class NamedRange: name: str; ref: str; scope: str="workbook"; value: Any=None   # value never populated
@dataclass
class Sheet:  name: str; cells: dict[str, Cell]; dimensions: tuple[int,int]=(0,0); hidden: bool=False
@dataclass
class Model:  file_path: str; file_hash: str; sheets: dict[str, Sheet]; named_ranges: dict[str, NamedRange]
```
`Sheet.cells` is keyed by A1 address (`"B12"`). `number_format == "General"` is stored as `None`. `hidden` and `is_merged` are parsed but **never used** by the diff or reports.

### 4.3 How cells are matched
**By sheet name and A1 address only.** There is no row/column alignment, no key-column matching, no move detection. Core (`diff.py::_diff_sheet`): cells only in A → `removed`; only in B → `added`; in both:
```python
value_changed   = _cell_value_key(cell_a) != _cell_value_key(cell_b)
formula_changed = cell_a.formula != cell_b.formula
format_changed  = cell_a.number_format != cell_b.number_format
if value_changed or formula_changed:   -> "changed"
elif format_changed:                    -> "format_changed"
```
Value equality key:
```python
def _cell_value_key(cell):
    if cell is None: return (None,)
    val = cell.value
    if isinstance(val, str):  return ("str", val)
    if isinstance(val, bool): return ("bool", val)
    if isinstance(val, (int, float)): return ("num", val)
    return ("other", str(val))      # datetimes etc. compared as strings
```
So `1 == 1.0`, but `True != 1`, `"1000" != 1000` (hence CSV vs XLSX reports every number as changed). Within a sheet, changes are emitted in the order **removed, added, changed/format_changed**, each group sorted as **strings** (so `B10` sorts before `B2`).

### 4.4 How formulas are compared
- **In the diff itself:** exact string equality of the formula text (`cell_a.formula != cell_b.formula`) — case, spaces and `$` matter.
- **Analysis (`formula.py`)** is separate and only used by CLI `--formulas`, the AI prompt and `/api/...` helpers: `parse_formula` uses openpyxl's `Tokenizer` (regex fallback if tokenising fails) to list functions and cell/range references; `compare_formulas` returns added/removed functions and references, `range_changed`, `is_structural`; `summarize_formula_change` prints e.g. `"Formula modified (same functions/refs)"` — i.e. it **cannot describe a changed constant** (`1.05 → 1.07`).
  ```python
  tokens = _tokenize(formula)
  func_names = [t.value[:-1].upper() for t in tokens if t.type == "FUNC" and t.subtype == "OPEN"]
  operands   = [t.value for t in tokens if t.type == "OPERAND" and t.subtype == "RANGE" and CELL_OPERAND_RE.fullmatch(t.value)]
  ```
  Function names (`LOG10`), string literals (`"Q1 2024"`) and quoted sheet names are handled correctly on this branch (on `main` a regex produced false references).

### 4.5 Sheets added / removed / renamed
Sheets are matched **by name** (set difference). On this branch removed+added sheets are then paired as a **heuristic rename** when ≥50% of the larger sheet's cells have the same address *and* same value:
```python
def _sheet_similarity(a, b):   # share of cells with same address and equal value key
    same = sum(1 for ref, ca in a.cells.items() if (cb := b.cells.get(ref)) is not None and _cell_value_key(ca) == _cell_value_key(cb))
    return same / max(len(a.cells), len(b.cells))
```
Renamed pairs are then diffed cell by cell (changes are labelled with the **new** name). Sheet reordering and hidden/visible changes are **not** reported. Total:
```python
sheet_level_changes = len(sheets_added) + len(sheets_removed) + len(sheets_renamed)
result.total_changes = cells_changed + cells_added + cells_removed + cells_format_changed + sheet_level_changes
```
(On `main` a renamed sheet produced `total_changes == 0`.)

### 4.6 Named ranges, formatting, other workbook features
- **Named ranges:** workbook-scope via `wb.defined_names`; sheet-scope (this branch) via `ws.defined_names`, stored under key `"Sheet!Name"`. Compared **by reference string only** (`old_ref != new_ref`); resolved values are not read. Unresolvable names (`#REF!`) are silently skipped.
- **Formatting:** only the **number-format string** is compared. Fonts, fills, borders, column widths, hidden rows/columns, conditional formatting, data validation, comments, charts, images, protection, tables and VBA are **not read**.

### 4.7 Row/column alignment (`align.py`; Phase 4 — replaces the old `shifted.py` detector)

`align_sheets(sheet_a, sheet_b)` returns a `SheetAlignment` with row and column `AxisAlignment`s (pairs, inserted, deleted, moved, blank-inserted, blank-deleted) plus the per-cell relative-form signatures it computed (`sig_a`/`sig_b`, reused by the diff). If both sheets have identical cells (addresses, constants and formulas) nothing can have moved and the identity alignment is returned without work.

Line matching per axis (`align_axis`), in order:
1. **Content pass:** `difflib.SequenceMatcher` over per-line signatures (a row's signature is the tuple of its cells' relative-form signatures: formulas as R1C1 text via `formula.to_r1c1`, constants by value). Equal blocks match.
2. **Label pass:** inside a `replace` block, a second SequenceMatcher over line labels (first non-formula text cell) rescues edited rows; unmatched lines are paired with unique sentinels so they never match each other.
3. **Moved blocks:** difflib only emits order-preserving matches, so a block that *moved* is invisible to it. Unmatched lines on both sides are grouped into consecutive runs; runs with identical content on both sides are paired as moves (this is deliberately not a general LIS over all anchors — it finds whole identical runs).
4. **LIS:** the matched pairs that the longest order-preserving subsequence leaves out are reclassified as a moved run (out of place relative to the anchors).
5. **Residual 1:1 pairing:** per gap between anchors, leftover unmatched lines are paired left-to-right one-to-one — this is what lets an edited row next to an inserted row become "one edit + one insert" instead of a replace block.

`AxisAlignment.map_a(index)` maps any A line into B's coordinates, interpolating with anchor offsets for lines the alignment did not pair (used by `WorkbookMapper.map_cell` to remap formula references when comparing formulas across an insertion).

Structure events (`diff._structure_events`): inserted/deleted/moved runs become `StructuralEvent`s (`row_inserted`/`row_deleted`/`row_moved`/`column_*` with index, count, affected-cells count and a preview of the first cells). Contiguous segments merge into one event; blank-row netting subtracts blank rows that were already counted as deleted so a cleared row is not reported as delete + phantom insert.

The alignment drives the cell diff (`diff._diff_sheet`): a cell inside an inserted/deleted row or column is reported **once** as a structural event, never as per-cell added/removed. Formula equality (`formula.formulas_equivalent`) converts both formulas to relative R1C1 form; when the alignment is non-identity, A's references are first remapped into B's coordinates through `WorkbookMapper`, so `=SUM(B2:B11)` above a new row 2 is the same formula as `=SUM(B3:B12)`, while a reference that now targets a different line item is a change. B-side relative forms come from the alignment's cached signatures (no second conversion).

Complexity: difflib is near-linear on distinct signatures; the LIS is O(n log n); the residual pairing is linear. `scripts/benchmark.py` builds 20,000 rows × 20 columns with 10 edits and one Excel-adjusted inserted row (it writes version B directly — `openpyxl`'s `insert_rows` does not adjust formulas, Excel does): parse ≈ 24 s for both files, engine (align+diff) ≈ 12 s best-of-3 with the budget load-calibrated (`_calibration()`) and set to 15 s.

### 4.8 Classify, group, rank, check (`result.py`, `checks.py`; Phase 5)

`diff_models` now keeps the per-sheet `SheetAlignment`s on `DiffResult.alignments` (keyed by A's sheet name; `checks.py` maps B's name back through the renames), so consumers can ask coordinate questions without re-aligning.

- **Classify:** every `Change` carries `reason` (`value_changed`, `formula_changed`, `formula_and_value`, `format_only`, `cell_added`, `cell_removed`) and `severity` from its `impact_count` on file B: high > 10 dependents (the same threshold as `Impact.is_high_impact`), medium ≥ 1, low otherwise. `summary.high_impact` counts the high ones.
- **Group:** `groups` holds one group per row with ≥ 2 changes (`kind: "row"`), one per single change (`"single"`), and one per structural event (`"event"`, pointing at `structure[i]`). Ranked by severity (high first), then by first member position. `ChangeGroup` = id, kind, sheet, label, index, change_ids, event, severity.
- **Check (`checks.py::run_checks`):** `ref_lost` (high) — a formula in B contains `#REF!` (Excel already lost the target); `ref_to_blank` (medium) — a same-sheet formula reads cells on a newly inserted row/column — `blank_inserted` lines included — that are still empty (capped at 64 cells per reference so whole-column reads are not enumerated); `value_unmoved` (low) — formula changed but Excel's saved value did not. One `Check` per (sheet, code) with a count in the message; `summary.checks_failed` counts them. Console and Markdown reports print a Checks section; JSON carries the full list.
  - **AI prompt:** `build_diff_summary` now includes structural events, the high-impact count and the checks.

  ### 4.9 Review workflow (`review.py`; Phase 6)

  A review is local-first state about one exact result object, stored in a single DuckDB (`reviews.db`, or
  `YORAITO_REVIEW_DB`) — deliberately separate from the per-file version store in `version.py`.

  - **Store:** `ReviewStore` keeps `reviews` (review_id, status, file names + sha256, report JSON, signed payload,
    signature, signer, time), `decisions` (review_id, target, choice, comment, reviewer, decided_at — `at` is a
    DuckDB reserved word) and `signing_keys` (review_id → hex key, used when no `YORAITO_SIGNING_KEY` is set).
  - **Decisions:** `decide(review_id, target, choice)` accepts a change id (`c…`) or a group id (`g…`); deciding a
    group covers its member changes. Choices: approved / rejected / needs_info / skipped. Status is `reviewed` when
    every change id has a decision (directly or via a group), `open` otherwise; a `signed_off` review is frozen.
  - **Sign-off:** `sign_off` requires the reviewed state, then writes an HMAC-SHA256 over a canonical JSON payload
    (report + decisions + signer + time). `verify` recomputes the HMAC and re-checks the stored report against the
    payload, so editing either fails — tamper evidence, not a PKI signature (the key lives locally or in the package).
  - **Packages:** `export_package` writes a JSON file (report, decisions, status, signature, signed payload, signing
    key); `import_package` restores it into another store verbatim; duplicate imports are refused.
  - **On the result:** `DiffReport.review` (optional `Review`: review_id, status, decisions, signed_by, signature,
    signed_at) is merged in by `get_review`; a fresh diff carries `review = null`.
  - **CLI:** `yoraito-model-diff review start|list|show|decide|sign|verify|export|import`.

---

## 5. Output format (JSON)

*(Phase 1 snapshot; since Phase 2 all outputs are built by `result.build_diff_report` from `schema.DiffReport` — the shapes below are historical. The published contract is `docs/result.schema.json`.)*

Three near-identical shapes exist, built in different places (duplicated code — see §14).

**A. Web `/api/diff`** (`web/app.py::_diff_payload`) — real output for `testing/model_v1.xlsx` vs `model_v2.xlsx`:
```json
{
  "file_a": "model_v1.xlsx",
  "file_b": "model_v2.xlsx",
  "summary": { "total_changes": 4, "cells_changed": 2, "cells_added": 2, "cells_removed": 0, "cells_format_changed": 0 },
  "sheets": { "added": [], "removed": [], "unchanged": ["Model"], "renamed": [] },
  "named_ranges": { "added": [], "removed": [], "changed": [] },
  "changes": [
    { "sheet": "Model", "cell": "A6", "type": "added",   "old_value": null, "new_value": "Marketing",
      "old_formula": null, "new_formula": null, "old_format": null, "new_format": null },
    { "sheet": "Model", "cell": "B6", "type": "added",   "old_value": null, "new_value": 50, "old_formula": null, "new_formula": null, "old_format": null, "new_format": null },
    { "sheet": "Model", "cell": "B2", "type": "changed", "old_value": "=B1*1.05", "new_value": "=B1*1.07",
      "old_formula": "=B1*1.05", "new_formula": "=B1*1.07", "old_format": null, "new_format": null },
    { "sheet": "Model", "cell": "B3", "type": "changed", "old_value": 600, "new_value": 650, "old_formula": null, "new_formula": null, "old_format": null, "new_format": null }
  ]
}
```
Field rules: `type ∈ {"added","removed","changed","format_changed"}`; `old_*` null for added, `new_*` null for removed; values are JSON-safe (`str/int/float/bool`, otherwise `str(value)`); `format_changed` rows carry no formula fields; `/api/diff-sheets` returns the same shape with `url_a`/`url_b` instead of `file_a`/`file_b`. No hashes, shift data or impact data are included.

**B. `report.generate_json`** (CLI `--format json`, `/api/export/json`, MCP export): same body plus `hash_a`, `hash_b` (SHA-256 of each input) and `file_a`/`file_b` as the **paths given** (full local paths in CLI/MCP; temp paths via web). No cap on `changes`.

**C. MCP `modeldiff_compare`:** same fields but `file_a/file_b` are the input paths, no `old_format/new_format`, **`changes` capped at 200**, and (inconsistency) `sheets` has no `renamed` key.

**Impact (`/api/impact`, `modeldiff_impact`)** for the same files, cell `B2`:
```json
{"sheet":"Model","cell":"B2","direct_dependents":["Model!B4"],"all_dependents":["Model!B4","Model!B5"],
 "impact_count":2,"is_high_impact":false,
 "impact_chain":[["Model!B2","Model!B4"],["Model!B2","Model!B4","Model!B5"]]}
```
There is no JSON schema file or versioned contract.

---

## 6. Impact analysis

**Yes, a dependency graph exists** — `impact.py::DependencyGraph`, built from **file B only** ("after" state):
1. One `DependencyNode` per non-empty cell, key `"Sheet!A1"`; numeric coordinates precomputed per sheet.
2. For each formula cell, `extract_references(formula)` (tokenizer) yields operands; each is resolved by `_resolve_reference`, which handles `A1`, `A1:B5` (every existing cell in the rectangle), whole column/row (`A:A`, `2:3`), `Sheet!A1`, `'My Sheet'!A1:B5`, and defined names (workbook or `"Sheet!Name"`, depth-limited to 3):
   ```python
   bounds = _parse_bounds(address)
   if bounds is None:  # maybe a defined name
       for name in (f"{current_sheet}!{ref}", ref): ...
   area = (col_hi - col_lo + 1) * (row_hi - row_lo + 1)
   if area <= len(coords):  # enumerate addresses  else: scan existing cells (huge ranges)
   ```
   Unqualified references mean the formula's own sheet (on `main` they leaked to any sheet).
3. Edges: `node.dependents` / `node.dependencies` (sets of keys). `get_dependents` is a BFS over `dependents` with a visited set (cycle-safe). `analyze_impact_from_diff` analyses **changed and removed** cells; `is_high_impact = len(dependents) > 10`.
4. `get_impact_chain` returns only paths of **length ≤ 2 hops** (direct, and one level further), not full chains:
   ```python
   for dep in self.nodes[key].dependents:
       chains.append([key, dep])
       for next_dep in self.nodes[dep].dependents: chains.append([key, dep, next_dep])
   ```

**No recalculation exists.** Nothing evaluates formulas or computes new values; impact is purely structural ("these cells read this cell"). Not handled: `INDIRECT`/`OFFSET`, structured table references, 3-D (`Sheet1:Sheet3!A1`) and external-workbook references, references to empty cells (no node), CSV (no formulas detected). Removed cells are not nodes in B → always 0 dependents. Added cells are not analysed.

---

## 7. AI layer

- **Providers (`llm.py`, the only selection point on this branch):** OpenAI-compatible endpoints via the `openai` SDK (OpenAI, Ollama at `http://localhost:11434/v1`, vLLM/LM Studio), and Anthropic via the `anthropic` SDK. `main` had a second, divergent system in `ai_summary.py` (removed).
- **Config — only these env vars are read:** `YORAITO_AI_PROVIDER` (`openai|anthropic|ollama` — **required to enable AI since Phase 8**), `YORAITO_AI_API_KEY`, `YORAITO_AI_BASE_URL`, `YORAITO_AI_MODEL`, `YORAITO_AI_TIMEOUT` (default 120 s), `YORAITO_AI_PROBE_TTL` (default 300 s). `OPENAI_API_KEY`/`ANTHROPIC_API_KEY` are deliberately ignored (tested). A bare `YORAITO_AI_API_KEY`/`YORAITO_AI_BASE_URL` (no provider) still implies OpenAI-compatible usage — the user set those variables on purpose — but **a running Ollama alone never enables AI**: the silent auto-probe is gone (Phase 8 "off by default"; `check_llm_available` still reports what is installed so the UI can say so).
- **Per-session probe cache (Phase 8):** `list_local_models` caches a local server's listing per base URL for `YORAITO_AI_PROBE_TTL` seconds, so `/api/llm-status` and repeated AI requests do not re-probe (or block on an absent server) on every call.
- **Models:** OpenAI default `gpt-4o-mini`; Anthropic default `claude-sonnet-5-5`; Ollama/local: **first installed model** from `/api/tags` or `/models` (fallback `llama3.2`); `YORAITO_AI_MODEL` overrides. Sampling: OpenAI path `temperature=0.3, max_tokens=2000`; Anthropic `max_tokens=2000`. `max_retries=0` on both SDKs.
- **When it runs:** only on request — CLI `--ai-summary`, web "AI Summary" button (re-uploads both files), MCP `modeldiff_summary(ai=true)`. If `total_changes == 0` it answers locally "No changes detected…" without calling an LLM.
- **System prompt (verbatim, `ai_summary.py`):**
  ```
  You are a financial model reviewer. Given a diff between two versions of a financial model (Excel workbook), explain what changed in plain English.

  Rules:
  1. Focus on the most impactful changes (values, formulas, structure).
  2. Group related changes together.
  3. Highlight assumptions that changed (growth rates, margins, etc.).
  4. Note any formula changes that could affect calculations.
  5. Be concise — 3-5 bullet points maximum.
  6. Do not invent numbers. Only use numbers copied verbatim from the diff.
  7. If the diff is empty, say "No changes detected."
  8. Every bullet point must end with a citation in square brackets listing the exact
     cells it describes, as written in the diff (e.g. [Sheet1!B2] or [Sheet1!B2, Sheet1!B3]).
     Never cite a cell that is not in the diff.
  ```
- **User prompt = `build_diff_summary(diff_result)`**; real payload for the v1/v2 files:
  ```
  File A: testing\model_v1.xlsx
  File B: testing\model_v2.xlsx
  Total changes: 4
    Cells changed: 2
    Cells added: 2
    Cells removed: 0

  Sheet: Model
    A6: + 'Marketing'
    B6: + 50
    B2: '=B1*1.05' -> '=B1*1.07'  (formula: Formula modified (same functions/refs))
    B3: 600 -> 650
  ```
  **Data sent to the provider:** the two input paths (full local paths from the CLI; temp-dir paths via the web app), counts, sheet names, and up to **20 changes per sheet** (cell ref, old/new value via `repr`, formula-change description). **Not sent:** unchanged cells, `format_changed` cells, named-range changes, renamed sheets, shifts, impact, anything past 20 per sheet. Because per-sheet order is removed → added → changed, **large diffs can cut off the "changed" cells first.**
- **Output validation (Phase 8: audited, not trusted).** The system prompt requires every bullet to end with cell citations (rule 8). `audit_summary` then checks the reply against the diff before it is shown: citations naming cells absent from the diff (changes + impact dependents) are dropped, a bullet whose citations are all invalid gets `[unverified]`, a bullet with no citations gets `[unverified]`, and numbers that appear nowhere in the prompt text are marked `not found in the diff` (counts 1–10 are exempt; `7%` also matches a diff that stores `0.07`; commas ignored). Verdicts stay visible in the text. `/api/ai-summary` also returns `payload` — the exact prompt text — so the UI can show what is sent before anything leaves the machine. Any exception still becomes `"AI summary failed: …"` followed by `_basic_summary` (counts only). The web UI renders the text with `textContent`.
- **Design guarantee** (`skills/yoraito-model-diff.md`, `PLAN.md`): "code calculates diffs, AI only explains" — true structurally (the LLM only receives diff text and cannot alter results).
- **Verified on this machine:** auto-detection listed three installed local models and selected the first; a reply was returned from a small local model (poor quality); two larger local models timed out at 8–100 s on this hardware. OpenAI/Anthropic calls were **not** exercised.

---

## 8. Interfaces

### 8.1 Web server (`web/app.py`)
- **Framework:** FastAPI + Uvicorn. **Bind:** `127.0.0.1`, port `YORAITO_PORT` or `17842`. Start: `yoraito-model-diff-web`, `yoraito-model-diff web [--port N]`, or `installer_entry.py`.
- **Auth: none** (no login, sessions, tokens). Protection is network-level only: `TrustedHostMiddleware` (hosts `localhost`, `127.0.0.1`, `[::1]`, `testserver`), CORS limited to localhost origins by regex (`allow_credentials=False`, methods GET/POST), and a middleware that returns **403 for any non-GET request whose `Origin` is not localhost** (CORS alone doesn't stop a browser sending a simple cross-site POST). On `main`: `allow_origins=["*"]` + credentials.
- Handlers are plain `def` (run in FastAPI's thread pool). `/docs`, `/redoc`, `/openapi.json` are **disabled** (404, Phase 1). Errors: `ModelDiffError` → `{"detail": <safe message>, "code": <stable code>}` with the error's HTTP status; any other exception → HTTP 500 `{"detail": "Internal error (ref xxxxxx)…", "code": "internal_error", "ref"}` and the traceback goes to the local log only.

| Route | Purpose |
|---|---|
| `GET /` | serves the React build (`static/dist/index.html`, Phase 7) or `static/index.html` (legacy) |
| `GET /assets/*`, `GET /static/*` | built Vite assets; legacy static assets |
| `POST /api/diff` | multipart `file_a`, `file_b` → result JSON |
| `POST /api/review/start` | multipart `file_a`, `file_b` → `{"review_id", "report"}` (Phase 7) |
| `GET /api/review/list` | reviews in the store (`YORAITO_REVIEW_DB`, default `reviews.db`) |
| `GET /api/review/{id}` | `{"status", "report"}` with `report.review` merged in |
| `POST /api/review/{id}/decide` | body `{target, choice, comment, reviewer}` → `{"status", "report"}` |
| `POST /api/review/{id}/sign` | body `{reviewer}` → `{"status", "signature", "report"}` |
| `GET /api/review/{id}/verify` | `{"ok": bool}` |
| `GET /api/review/{id}/export` | the review package as a JSON download |
| `POST /api/ai-summary` | same inputs → `{"summary": "..."}` |
| `POST /api/impact` | `file_b`, form `sheet`, `cell` → impact JSON (**not called by the UI**) |
| `POST /api/export/{markdown\|html\|json\|console\|pdf}` | `{"content","format"}`, or a PDF file |
| `POST /api/diff-sheets` | form `url_a`, `url_b` (credentials, if any, come from the server's `YORAITO_GOOGLE_CREDENTIALS`; the old `credentials_path` field is gone) |
| `GET /api/llm-status` | provider/Ollama availability (**not called by the UI**) |
| `GET /api/health` | `{"status":"ok","port":N}` |

Uploads: saved to `mkdtemp("yoraito-")/a.<ext>` / `b.<ext>` (server-chosen names; extension must be `.xlsx/.xls/.csv`), streamed in 1 MB chunks, 50 MB default cap (`YORAITO_MAX_UPLOAD_MB`).

**Front end (`static/`):** one page; global `diffData`; upload boxes, collapsible Google Sheets form, summary counters, sheets/named-range panels, Changes/AI tabs, text + type filter, export buttons. Every action re-uploads the files. Errors via `alert()`. Does **not** show formula columns, renamed sheets beyond a line of text, impact, or shifts.

### 8.2 CLI (`cli.py`; entry `yoraito-model-diff`, also `python -m yoraito_model_diff`)
```
yoraito-model-diff A B [--format console|html|markdown|json|pdf] [--out F] [--formulas] [--impact] [--shifts] [--ai-summary]
yoraito-model-diff --sheets URL_A URL_B
yoraito-model-diff save FILE [-m MSG] [--author A] [--branch B]
yoraito-model-diff history FILE [--branch B] [--limit N]
yoraito-model-diff vdiff FILE VERSION_A VERSION_B
yoraito-model-diff rollback FILE VERSION_ID [--branch B]
yoraito-model-diff branch FILE NAME [--from-version V]
yoraito-model-diff review start FILE_A FILE_B | list | show ID | decide ID TARGET CHOICE [--comment C] [--reviewer R] | sign ID [--reviewer R] | verify ID | export ID OUT | import PACKAGE
yoraito-model-diff web [--port N]
```
Version subcommands, `review` and `web` are routed by hand before `argparse` runs. The default run prints its own summary and then the full console report (summary appears twice). `--impact` re-parses file B. Review commands use the store at `reviews.db` (or `YORAITO_REVIEW_DB`).

### 8.3 MCP server (`mcp_server.py`, entry `yoraito-model-diff-mcp`, stdio)
Seven tools: `modeldiff_compare(file_a,file_b)`, `modeldiff_summary(file_a,file_b,ai)`, `modeldiff_impact(file_a,file_b,sheet,cell)`, `modeldiff_export(file_a,file_b,format,output_path)`, `modeldiff_version(file_path,message,author,branch)`, `modeldiff_rollback(file_path,version_id,branch)`, `modeldiff_compare_sheets(url_a,url_b,credentials_path)`. Built with `from mcp.server.mcpserver import MCPServer` — **verified against `mcp` 2.3.0** (it does not exist in 1.x; hence `mcp>=2.0`). Every tool is wrapped by `_safe`: expected problems are raised as the SDK's `ToolError` with the safe message (the SDK passes only `ToolError` text to the agent and masks every other exception as "Error executing tool …"); unexpected ones become `ToolError("Internal error (ref …)")` with the traceback logged. `modeldiff_compare_sheets` no longer takes a `credentials_path`. Tools take arbitrary local paths, and export can write to any path (no sandbox, no auth) — by design for a local agent tool. The skill doc `skills/yoraito-model-diff.md` describes the workflow; tool names there were corrected to underscores on this branch.

### 8.4 Google Sheets path (`gsheets.py`)
- **Public:** `urllib.request.urlopen("https://docs.google.com/spreadsheets/d/{id}/export?format=csv")` → **first tab only**, named `"Sheet1"`, values only, numeric guessing (`"."` → float else int); a 30 s timeout and the file-size cap apply (Phase 1); failures raise `SheetFetchError` with a generic message (details in the log). The `sheet_name` branch that adds `&sheet=` is unreachable from `parse_google_sheet`.
- **Authenticated:** only when the *server environment* sets `YORAITO_GOOGLE_CREDENTIALS` (path to a service-account JSON; never accepted from a request, CLI argument or MCP call): `gspread` service account (`spreadsheets.readonly` scope), `ws.get_all_values()` for every tab (formatted display values, so formulas are generally not captured); `dimensions = (ws.row_count, ws.col_count)` = the *grid* size (often 1000×26), which feeds the O(n²) shift detector.
- Used by CLI `--sheets` (public only), `/api/diff-sheets`, and MCP `modeldiff_compare_sheets`. Not exercised against Google in this investigation.

### 8.5 Add-in code
- **Excel (`addins/excel/`)**: task-pane manifest + `excel-addin.html` reading the open workbook with `Office.context.document.getFileAsync`, then POSTing it with a user-picked second file to `http://localhost:17842/api/diff`. **Broken as shipped:** the manifest points to `https://localhost:17842/static/excel-addin.html` (server is HTTP; the file is not in `web/static/`), `icon.png` doesn't exist, the manifest `Id` is a placeholder GUID, and the `sessionStorage` handoff to the web app is never read.
- **Google Sheets (`Code.gs`)**: `UrlFetchApp` runs on Google's servers and cannot reach the user's `localhost`, so the design cannot work.
- `docs/netsuite-relay.html` posts to `/api/netsuite/callback`, which does not exist in this app (belongs to `yoraito-sync`; same port number).

---

## 9. Reports (`report.py`)

| Format | How | Caps / notes |
|---|---|---|
| console | string list joined with newlines; **no colour** despite the docstring | first 100 changes |
| Markdown | one table per sheet; pipe characters and newlines in values are escaped | 50 changes per sheet; shows a formula row under changed cells |
| HTML | hand-built string list, inline CSS, one table per sheet (not side-by-side), all dynamic fields passed through `_html_escape` (this branch) | 100 per sheet; file/sheet/cell text escaped |
| JSON | `json.dumps(data, indent=2, default=str)` | **no cap** |
| PDF | optional `reportlab` (platypus tables); `ImportError` message if missing; web returns HTTP 501 | 50 per sheet, values truncated to 30 chars, no formulas or named ranges |

`write_report()` writes Markdown/HTML/JSON as UTF-8 (this branch; `main` used the Windows default encoding). Console/Markdown/HTML/PDF omit shift and impact data. Timestamps are local time.

---

## 10. Version history (`version.py`)

- **Storage:** one DuckDB file **per model file**, next to it: `.{stem}.model-diff-versions.duckdb` (`default_db_path`). On `main` it was one shared `.model-diff-versions.duckdb` per folder (histories of different files mixed); old files are not migrated. `*.duckdb` is in the repo `.gitignore` (not in users' folders).
- **Schema** (`CREATE TABLE IF NOT EXISTS`, no schema versioning/migrations):
  ```sql
  versions(version_id PK, file_path, file_hash, message, author, created_at TIMESTAMP, parent_version, branch DEFAULT 'main', metadata JSON)
  version_data(version_id, sheet_name, cell_ref, value, formula, number_format, PRIMARY KEY(version_id, sheet_name, cell_ref))
  branches(branch_name PK, head_version, created_at)
  ```
  No foreign keys. `version_id = v{YYYYmmddHHMMSS}-{hash8}-{uuid6}`. `metadata` is always `{}`.
- **Save:** parse the file; **skip if the same `file_hash` already exists on that branch** (returns the existing version); parent = current branch head; inside one `BEGIN/COMMIT` transaction insert the version row, `executemany` the cell rows, upsert the branch head (rolled back on error).
- **Compare (`diff_versions`):** rebuild a `Model` from `version_data` and call `diff_models`. Fidelity loss: values are stored as strings and re-typed by `_deserialize_value` (`"007"`→`7`, `"1.50"`→`1.5`, dates stay strings); named ranges, sheet dimensions, hidden/merged flags are **not stored** (so named-range and shift diffs don't work across versions).
- **Rollback:** `VersionHistory.rollback(version_id)` copies the old version's rows into a **new** version (author hard-coded `"user"`, message `"Rollback to …"`) and moves the branch head. **The file on disk is never restored and the original bytes are not stored**, so a version cannot reproduce its `.xlsx`. CLI and MCP now say "history updated only".
- **Branches:** `create_branch` points a new branch at an existing version; `save --branch` appends to it. **No merge, checkout or file restore.** DuckDB is single-writer: two processes writing the same history will conflict.

---

## 11. Security

- **Read limits** (`limits.py`; shared by web, CLI and MCP through `parse_file`; env overrides): file ≤ 200 MB (`YORAITO_MAX_FILE_MB`; web uploads ≤ 50 MB via `YORAITO_MAX_UPLOAD_MB`); unpacked `.xlsx` ≤ 1 GB (`YORAITO_MAX_UNCOMPRESSED_MB`); any zip entry over 50 MB refused above 200:1 compression (`YORAITO_MAX_ZIP_RATIO`); ≤ 5,000,000 cells (`YORAITO_MAX_CELLS`); 120 s read deadline (`YORAITO_PARSE_TIMEOUT_S`). Zip and declared-dimension checks run **before** `load_workbook` (each sheet's head is read with a bounded 16 KB read, so a bomb is never decompressed); the cell count and the deadline are enforced again while reading because declared dimensions can lie. The deadline is **cooperative** and uses `time.perf_counter()` (`time.monotonic()` has ~15 ms resolution on Windows before Python 3.13, which made tiny deadlines unreliable on 3.11/3.12 — caught by running the matrix locally). A single huge `load_workbook` call cannot be interrupted; Phase 3's streaming reads make the deadline effective.
  ```python
  # limits.py
  if (info.file_size > limits.ratio_check_min_entry_bytes and info.compress_size > 0
          and info.file_size / info.compress_size > limits.max_zip_ratio):
      raise ParseLimitExceeded("The workbook looks like a compression bomb and was refused.")
  ```
- **XML parsing:** `defusedxml>=0.7.1` is a **declared** dependency (Phase 1), so openpyxl's XML-attack protection is on in every install (before: absent on a clean install, verified). Entity-expansion ("billion laughs") workbooks are refused as `CorruptWorkbook`; openpyxl re-wraps defusedxml's exception in a plain `ValueError`, so `parser._caused_by_forbidden_xml` walks the exception chain.
- **Errors** (`errors.py`): `ModelDiffError` subclasses (`UnsupportedFile`, `InputFileNotFound`, `FileTooLarge`, `ParseLimitExceeded`, `CorruptWorkbook`, `ParseTimeout`, `SheetFetchError`, `FeatureUnavailable`) carry a user-safe `message` and a stable `code`; they contain no paths, exception text or cell contents. Web: safe message + code, or a generic 500 with a `ref`; CLI: safe message (`--debug` for the traceback); MCP: `ToolError` with the safe message. `UnsupportedFile` also subclasses `ValueError` and `FeatureUnavailable` also subclasses `ImportError` for backwards compatibility. AI failures return a short reason (timeout / unreachable / HTTP status / error type), never provider text.
- **Logging** (`log.py`): stdlib `logging` to stderr (stdout is reserved for MCP), optional `YORAITO_LOG_FILE`, level `YORAITO_LOG_LEVEL`. INFO and below record event codes and counts only; tracebacks are logged at ERROR/WARNING and may contain file paths. Uvicorn's default access log (request lines, no bodies) is unchanged. No audit log, no error-tracking service.
- **Temp files:** web requests use a per-request `tempfile.mkdtemp(prefix="yoraito-")`, removed in a `finally` (PDF: by a `BackgroundTask` after the response). A hard kill can leave a folder behind.
- **Upload names:** never used as paths; extension whitelist; typed `FileTooLarge` (413) on oversize.
- **Web exposure:** no auth; loopback bind; `TrustedHostMiddleware`, localhost-only CORS and a 403 for a foreign `Origin` on non-GET requests (§8.1); `/docs`, `/redoc`, `/openapi.json` disabled; the client can no longer name a server-side credentials file. MCP tools can read/write arbitrary paths by design.
- **Network calls the code can make** (grepped): LLM endpoints you configure; a local Ollama probe `http://localhost:11434`; `docs.google.com` CSV export (30 s timeout, size-capped) and the Google Sheets API (gspread) for Sheets; the Excel add-in page loads `office.js` from `appsforoffice.microsoft.com`. No telemetry or update checks. With a **cloud** LLM, changed-cell values and file paths leave the machine (§7).
- **Local data at rest:** version DB stores every cell value/formula unencrypted next to the model; stores `file_path` as given.
- **Supply chain:** `uv.lock` pins 64 packages with hashes; CI runs `uv lock --check`, installs with `--locked`, and runs `scripts/check_licenses.py` (denies GPL/AGPL/SSPL/BUSL/commercial; weak copyleft/unknown need a reasoned allow-list entry); GitHub Actions are pinned to commit SHAs with read-only `contents` permission. No dependency-vulnerability scanning yet. `install.sh` header advertises a `curl | bash` install; `install.bat` edits the **user** PATH via PowerShell.

---

## 12. Tests

- **Framework:** pytest (+ pytest-asyncio for MCP tests, httpx via FastAPI `TestClient`). All fixtures are built on the fly with openpyxl in `tmp_path`; there is no fixtures directory. `conftest.py` has an **autouse fixture** that clears `YORAITO_AI_*` and makes `llm._fetch_json` raise, so tests never reach a real LLM/Ollama (before this, "no AI" tests silently called a developer's local Ollama and took ~70 s).
- **Result (this branch):** **197 passed** in a clean environment built from `uv.lock` (includes the 7 MCP tests), on Python 3.11.18, 3.12.10 and 3.13.13 (Windows; the Linux/macOS legs run only in CI and have not been executed yet). Without the `mcp` package `tests/test_mcp.py` cannot be collected.

| File | Tests | Covers |
|---|---|---|
| `test_parser.py` | 13 | xlsx/csv, formulas, merged, hidden, named ranges |
| `test_diff.py` | 11 | changed/added/removed cells, sheets, formats, named ranges |
| `test_formula.py` | 21 | parsing, comparison, dependencies |
| `test_impact.py` | 12 | graph, chains, high-impact flag, cross-sheet |
| `test_align.py` | 16 | Phase 4: inserts/deletes top/middle/end with zero false changes, blank rows, edited+inserted neighbours, moved blocks, moved formulas, Excel-adjusted SUM ranges, structure in the schema |
| `test_values.py` | (Phase 3) | cached values, value effects, saved-values status |
| `test_ai_summary.py` | 10 | prompt build, mock LLM, failure fallback, provider selection |
| `test_report.py` | 9 | console/MD/HTML/JSON/PDF |
| `test_version.py` | 7 | save/list/diff/rollback/branch |
| `test_classify.py` | 15 | Phase 5: reasons, severities, groups ranked high-first, checks run and reported |
| `test_review.py` | 10 | Phase 6: start/decide/sign/verify, group decisions, tamper detection, package round trip, CLI loop |
| `test_web_review.py` | 6 | Phase 7: review endpoints over HTTP (start/decide/sign/verify/export, error paths, React index served) |
| `test_web.py` | 7 | health, index, diff, export, impact |
| `test_gsheets.py` | 6 | ID extraction, CSV parsing only |
| `test_foundation.py` | 4 | import, CLI help/missing files |
| `test_regressions.py` | 26 | review fixes (traversal, CORS/origin/host, temp cleanup, UTF-8, XSS, renames, ranges, quoted/cross-sheet/name refs, per-file history); **23 fail on `main`** |
| `test_phase1_hardening.py` | 32 | docs off, no client credentials path, safe errors (web/CLI/MCP), zip-bomb/cell/size/time limits through **web, CLI and MCP**, billion-laughs XML, defusedxml active |
| `test_license_check.py` | 25 | the licence gate denies GPL/AGPL/SSPL, flags LGPL/MPL/unknown, passes permissive licences |
| `test_mcp.py` | 7 | MCP tools (run with `mcp` 2.3.0) |

- **Coverage (measured ad hoc with `pytest-cov`, deliberately *not* a declared dependency): 75% overall** (2,284 statements, 580 missed): `errors` 100%, `shifted` 97%, `limits` 94%, `diff` 93%, `impact` 92%, `parser` 91%, `formula` 90%, `version` 89%, `web/app` 86%, `ai_summary` 81%, `log` 79%, `mcp_server` 71%, `report` 59%, `gsheets` 44%, `llm` 41%, `cli` 32%, `__main__` 0%. (68% at the start of Phase 1.)
- **Weak spots:** older tests encode some buggy behaviour (e.g. the MCP test saves two different files as versions of one model; shift tests don't check for false positives; `test_cli_missing_files` passes even if nothing raises). Untested: front end/JS, add-ins, PDF content, `/api/ai-summary`, `/api/diff-sheets`, live Google/LLM calls, large workbooks.
- **Benchmarks:** none in the repo (see §15 for ad-hoc measurements).
- **Run:** `uv sync --locked --all-extras && uv run pytest` (CI's way), or `pip install -e ".[all,dev]"` then `pytest`. Some test files do `sys.path.insert(0, "src")`.

---

## 13. Packaging and release

- **From source:** `pip install -e ".[all]"` (or pick extras); reproducible: `uv sync --locked --all-extras`. Console scripts: `yoraito-model-diff`, `yoraito-model-diff-web`, `yoraito-model-diff-mcp`.
- **`install.sh` / `install.bat`:** create a venv in `~/.yoraito-model-diff`, `pip install yoraito-model-diff[all]` **from PyPI** (whether the package is published could not be determined), write launcher scripts, add to PATH. Both now check for Python ≥3.11 (`main` said 3.9+ and referenced a non-existent `[all]` extra).
- **One-file executable:** `python build_installer.py` runs PyInstaller on `installer_entry.py` (bundles `web/static`, uses `os.pathsep` for `--add-data`, `--collect-submodules uvicorn`, keeps the console window). `installer_entry.py` starts the web app and opens the browser after 1.5 s (`YORAITO_NO_BROWSER=1` disables). **A real build has been run and tested (see §1).** The launcher also keeps `reviews.db` in the user data folder, picks a free port and reuses a running copy. On `main` the build bundled `_debug_entry8.py`, which started the server on port 17865 and exited after 15 s.
- **CI (`.github/workflows/ci.yml`, Phase 1):** job `lockfile` (ubuntu, 3.13): `uv lock --check`, locked install, `scripts/check_licenses.py`; job `test`: ubuntu/macos/windows × Python 3.11/3.12/3.13 (9 legs), `uv sync --locked --all-extras` then `uv run pytest -q`. `uv` is pinned to 0.13.7 (the version that wrote the lock); actions are pinned to SHAs. Reproduced locally for Windows × {3.11, 3.12, 3.13}; **not yet run on GitHub.**
- **Documentation/hosting:** `docs/index.html` is a static landing page (presumably GitHub Pages; not confirmed); README links "GitHub Releases" but no release or tag exists in the repo.
- Version `0.1.0.dev0`; no changelog; no signing (the code-signing certificate is listed as "needs purchase" in `ADMIN_GUIDE.md`, which concerns another product).

---

## 14. Known bugs, limits and technical debt

**Product limits (by design today)**
1. Formulas are compared, **not computed results** (§4.1); dependents of a changed input are not listed as changed; no recalculation exists.
2. ~~Row/column insertions cause mass "changed" cells~~ **fixed in Phase 4**: the alignment produces structural events, the cell diff skips cells inside inserted/deleted rows/columns, and formulas are compared through the workbook mapper (§4.7).
3. Cells match by address only; moves, reordered rows, sheet reordering and hidden/visible changes are not detected.
4. Only number formats are compared; no styles, comments, charts, validation, conditional formats, tables, VBA; `.xls/.xlsm/.xlsb` unsupported.
5. CSV: values are strings, formulas not detected, sheet always `Sheet1` → CSV vs XLSX reports every number as changed.
6. Impact: structural only; chains limited to 2 hops; model B only; removed cells report 0; no `INDIRECT/OFFSET`/tables/external or 3-D refs.
7. Rename detection is a 50% content heuristic (can mis-pair or miss).
8. Google Sheets: public path = first tab, values only; auth path values only.

**Correctness / design debt**
9. Version store: string round-trip changes types; named ranges/dimensions not stored; no file bytes → rollback can't restore a file; no schema versioning; per-file DB change orphans old shared DBs; rollback author hard-coded.
10. AI prompt: cuts at 20 per sheet in an order that drops "changed" cells first; includes full file paths; omits renames/named ranges/formats; no output validation; Ollama probe on every call; web AI button re-uploads files and may block up to the timeout (default 120 s).
11. JSON payloads are built in four places (`web/app.py`, `report.generate_json`, two in `mcp_server.py`); MCP payloads lack `renamed` and `old/new_format`; `format_changed` rows lack formula fields; cell order is lexicographic (`B10` before `B2`).
12. CLI: 26% test coverage; hand-rolled subcommand routing; duplicate summary output; `--impact` re-parses file B.
13. Web UI: no formula column or impact/shift view; `/api/impact` and `/api/llm-status` unused; every action re-uploads; `alert()` error handling; `.xls` is in the upload whitelist only to deliver an error message.
14. `reportlab` isn't in the base install, though the UI always shows "Export PDF" (it is in the `web` extra on this branch).
15. CI exists but has not yet run on GitHub (Linux/macOS legs); no dependency-vulnerability scanning; `mcp` (2.x pulls ~15 transitive packages) is a hard base dependency although only the MCP entry point needs it.
16. `gsheets.py::_parse_csv_content` computes `max_col` with an unreadable one-line expression; `sheet_name` branch unreachable; the parse deadline is cooperative only (cannot interrupt one huge `load_workbook`).
17. Documentation drift risk: `PLAN.md`/`MARKETING.md` describe unbuilt features; `ADMIN_GUIDE.md` and `docs/netsuite-relay.html` belong to `yoraito-sync` and share port 17842; `report.generate_console` docstring says "colored".
18. Untracked/mixed artefacts: `testing/` sample files not yet committed.

---

## 15. Performance

No benchmarks or large fixtures exist in the repo (test workbooks have a handful of cells). Ad-hoc measurements taken during this investigation on a developer laptop (Windows 11, Python 3.13.13; CPU/RAM not recorded) with synthetic workbooks: one sheet, 10 columns, a formula chain (each cell = cell above × 1.01) plus one `SUM`, two edits between versions. Wall-clock seconds, no profiler attached:

| Rows | Cells (≈) | File size | parse A | parse B | `detect_shifts` | `diff_models` (includes shifts) | impact (graph+BFS) |
|---|---|---|---|---|---|---|---|
| 500 | 5,000 | 27 KB | 0.11 | 0.11 | 0.05 | 0.05 | 0.08 |
| 1,000 | 10,000 | 49 KB | 0.18 | 0.21 | 0.16 | 0.16 | 0.15 |
| 2,000 | 20,000 | 92 KB | 0.45 | 0.68 | 1.29 | 1.35 | 0.78 |
| 5,000 | 50,000 | 221 KB | 0.61 | 0.75 | **8.30** | **8.31** | 2.18 |

- **Largest file tested: 5,000 rows ≈ 50,000 cells (221 KB).** Never tested: real-world workbooks, multi-sheet or very wide sheets, >50k cells, the web endpoints under load, DuckDB save time for large models, cloud-LLM latency.
- **Reading:** parsing and impact scale roughly linearly; the cell comparison itself is negligible; **`detect_shifts` dominates and grows super-linearly** (0.16 s → 1.29 s → 8.30 s for 1k → 2k → 5k rows) because of the O(rows²) LCS tables. Estimate (not measured): ~10,000 rows → 100 M table entries, on the order of 1 GB for the Python lists alone. An attempt to run the 5,000-row case under `tracemalloc` exceeded 280 s, so **peak memory was not measured reliably** (a traced run showed 10 MB at 500 rows and 16 MB at 1,000 rows, but tracing slows the run ~10×).
- Local LLM latency on the same machine: a ~1B-parameter model answered in ~64 s; larger local models timed out at 100–120 s.

---

## 16. Questions the code could not answer

1. Is the package published on PyPI, and are there GitHub releases, tags, issues or a Pages site? (`install.*` and the README assume PyPI/Releases; GitHub was not queried.)
2. Do the new CI legs for Linux and macOS pass? (Only Windows was run locally; the first GitHub run is the answer.)
3. Does the PyInstaller build produce a working executable on Windows/macOS/Linux?
4. What workbook sizes must be supported (rows, sheets, file MB)? The Phase 1 limits (200 MB / 1 GB / 5 M cells / 120 s) are guesses sized around the 20 MB model shown on the start-screen design.
5. Should the tool compare **computed values** (cached results, or recalculation)? Phase 3 of the roadmap assumes cached values only.
6. Should rollback restore the actual file (requires storing file bytes; Phase 6)? Is branch *merge* wanted (out of scope for now)?
7. Is comment/formatting/chart diffing in scope? (`.xlsm`/VBA is out of scope per the roadmap.)
8. What is the policy on sending data to cloud LLMs (Phase 8: off by default, no paths)?
9. Do the OpenAI and Anthropic code paths work live with current models (never called here)? Does the Google public CSV export and the `gspread` path work today?
10. The Excel/Sheets add-ins are out of scope per the roadmap: should their code be deleted or kept as prototypes?
11. How does this repo relate to `yoraito-core`, `yoraito-sync` and `yoraito-erp` (shared code, shared port 17842, `ADMIN_GUIDE.md`, NetSuite relay)? Should those files live here?
12. Hardware/OS matrix and performance targets (the §15 measurements were taken on one unrecorded laptop).
13. Who maintains the hosted `docs/` pages and does a code-signing/distribution plan exist (only an "admin guide" for another product mentions it)?
14. Library policy: `httpx` (BSD-3, needed by FastAPI's `TestClient`), `gspread` (MIT) and `google-auth` (Apache-2.0) are not on the roadmap's allow-list. They pre-date it (`gsheets.py` already imported the last two) and are kept pending approval.
