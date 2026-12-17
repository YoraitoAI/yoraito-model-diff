# yoraito-model-diff — architecture and what it achieves

Current as of the review-completeness release (header mapper, sheet-level review items, complete sign-off).
This page is the short "how it fits together".

## 1. The goal

A reviewer approves a financial model. Later someone changes it. The reviewer needs to answer one question
without rereading thousands of cells: **what changed since the version I approved, does it matter, and have I
looked at all of it?**

The tool takes two files, the approved version (BEFORE) and the new version (AFTER), and produces:

1. a precise list of what changed, tolerant of layout drift (inserted rows/columns, moved headers, retyped
   headers, renamed sheets);
2. a ranking by how much each change moves the model;
3. a record of the reviewer's decision on every item, sealed with a tamper-evident signature.

It is local-first: files are read on the machine running the server and are not uploaded anywhere. AI is off
unless explicitly configured, and never produces numbers.

## 2. Why two files (and what about live sheets)

A live shared sheet overwrites its old values, so "what changed" only exists if a reference copy exists. The
BEFORE file is that reference: the version that was approved, a saved copy, a version-history download from
Excel/Google Sheets, or a snapshot. The tool compares two snapshots; it does not watch a live sheet.
(`version.py` can save and compare snapshots from the CLI; the browser screens do not expose it yet.)

## 3. End-to-end flow

```
 BEFORE.xlsx ─┐                                                              ┌─ Accept / Query / Reject
              ├─ parse ─ header ─ align ─ diff ─ classify ─ group ─ review ──┤  (per item, with comment)
 AFTER.xlsx  ─┘  (limits) detect  rows &  cells   rank,      items    store    └─ sign-off (HMAC) ─ verify
                                  cols    +formula  checks                          └─ export package (JSON)
```

| Stage | Module | What it does |
|---|---|---|
| Parse | `parser.py`, `limits.py` | Streams `.xlsx`/`.csv` into a `Model` (cells, formulas, saved values, row formatting). Zip/dimension pre-flight, cell cap, wall-clock deadline. `.xls` is refused with instructions. |
| Header detection | `headers.py` | Finds each sheet's header row (text row over data, year/date period rows, bold/fill, known header words). Conservative: no confident answer means no header. Labels compared ignoring case, spacing, punctuation, any script. |
| Alignment | `align.py` | Aligns rows and columns of the two versions (content match, then labels, then moved blocks). An inserted/deleted/moved line is one structural event, and cells inside it are not reported one by one. Formulas are compared in relative R1C1 form. |
| Diff | `diff.py`, `formula.py` | Cell changes (value, formula, format), sheet added/removed/renamed (rename = same cells at the same address, or same rows wherever they sit), named ranges. |
| Impact and checks | `impact.py`, `checks.py` | How many cells depend on a change; flags `#REF!` formulas, formulas reading new blank lines, formula edits that did not move the value. |
| Result | `result.py`, `schema.py` | **One** versioned result object (`DiffReport`, JSON Schema in `docs/result.schema.json`). Web, CLI, MCP and library all return it. Builds the ranked **items** a reviewer works through. |
| Review | `review.py` | Local DuckDB store (`reviews.db` or `YORAITO_REVIEW_DB`): the exact result plus one decision per item, HMAC-SHA256 sign-off, verify, JSON package export/import. |
| Surfaces | `web/app.py` + `webui/` (React), `cli.py`, `mcp_server.py`, `report.py`, `gsheets.py` | Browser UI, command line, MCP tools, Markdown/HTML/PDF/JSON reports, public Google Sheets compare. |
| AI (optional) | `llm.py`, `ai_summary.py` | Off by default. When configured, summaries must cite cells and are audited against the diff. |

## 4. What the reviewer works through

Every result is a list of **items**, ranked by impact. An item is one of:

| Item | Example | Needs its own decision? |
|---|---|---|
| Changed cell, or a row with several changed cells | `Revenue.F8: 36000 → 69000` | Yes (deciding the row covers its cells) |
| Structural event | `Column D inserted`, `Row 10 deleted` | Yes |
| Sheet-level change | `Sheet 'Scenarios' added` (with its contents), `renamed`, `removed` | Yes |

`Changes found` always equals changed cells + structural events + sheet-level changes, and every one of them is
a visible item. Sign-off is blocked, in the UI and in the store, until every item has a decision.

## 5. What happens after the changes are found

Inside the platform the reviewer can see, per item: before and after values (or formulas when the file has no
saved values), what the cell feeds, a preview of inserted/deleted/added content, which header row was used, checks
raised and warnings. They record **Accept**, **Query modeller** or **Reject** with a comment.

Then:

1. Decisions are stored in the local review store. When every item is decided the review is `reviewed`.
2. **Sign-off** seals the report and all decisions with an HMAC-SHA256 (tamper evidence; the key stays on this
   computer and travels inside an exported package so it can be verified elsewhere). A signed review is frozen.
3. **Verify signature** detects any later alteration of the stored report or decisions.
4. **Review package (JSON)** exports report + decisions + signature for another store or an auditor.
   Markdown/HTML/PDF/JSON reports are available from the CLI (`--format`) and the API.

What the platform does **not** do today:

- It does not edit the workbook, and Reject / Query do not revert anything or notify anyone. They are
  recorded decisions. The modeller fixes the file in Excel and the new version is compared as a new review.
- It has no sheet-grid viewer: the reviewer sees changed cells and previews, not the whole sheet.
- It does not connect to a live sheet or an ERP, and has no user accounts or roles.
- Sign-off records rejected and queried items; it does not forbid signing with them. It guarantees that
  every item was looked at, not that every item was approved.

## 6. Data and trust

- Everything runs locally; `reviews.db` lives in the working directory unless `YORAITO_REVIEW_DB` is set.
- Hostile-file defences: `defusedxml`, size/cell/time limits, localhost-only host and origin checks, user-safe
  error messages (technical detail goes to the log).
- The signature is tamper evidence, not a PKI signature.
- AI is opt-in (saved AI settings in the app, or `YORAITO_AI_*` for CLI/MCP), shows the prompt that was sent, and its output is audited against the diff.
  The chat assistant (`assistant.py`, `/api/assistant/*`) adds only an on/off switch (in memory, off at every start) and
  reuses those settings and `llm.get_llm_call`; it sends comparison details as text, never the workbook files.

## 6b. Distribution

- Developers: install from source (`pip install -e ".[dev]"`); not on PyPI yet.
- Non-developers on Windows: the own-window desktop installer (`desktop/build_desktop.py`: Electron shell,
  PyInstaller backend and NSIS installer), built, installed and smoke-tested by `.github/workflows/release.yml`
  before a `v*` tag publishes it. Guide: `docs/INSTALL_WINDOWS.md`. Unsigned for now (SmartScreen warns once).
  It bundles the web UI and PDF export; AI providers use plain HTTP and are configured in the app; authenticated
  Google Sheets are left out. macOS is the one-file PyInstaller program (`installer_entry.py`, `build_installer.py`)
  zipped with a `.command` launcher and attached to the same release page.

## 7. Quality evidence

- 381 automated tests, run on Windows locally. The CI matrix is configured for Linux, macOS and Windows on
  Python 3.11-3.13; check the PR's checks for those results.
- Benchmark `scripts/benchmark.py`: 20,000 rows × 20 columns, 10 edits and 1 inserted row yields exactly
  those 11 changes (about 30 s end to end on a developer laptop; budget is load-calibrated).
- Header detector stress-tested on 3,000 random hostile sheets (no failures).
- Browser flow verified with a real Chrome: upload → compare → decide → sign → verify, no console errors.
- The Windows program was built and run from an unrelated folder: UI, diff, review, all four exports, the
  browser flow, busy-port and second-copy handling.
- Realistic test data: `scripts/make_realistic_models.py` (Faker, dev-only) writes a five-sheet model in two
  versions plus an answer key (`testing/realistic/EXPECTED_CHANGES.md`).

## 8. Known limits

- Files written by tools such as openpyxl carry no saved values, so only formulas can be compared. Files saved
  by Excel are fine.
- Header detection is deliberately conservative; an unusual layout yields no header and falls back to the
  previous positional behaviour. Merged-cell, table and freeze-pane signals are not available in read-only mode.
- Sheet rename detection is a similarity heuristic (50% of cells or rows).
- "Include formatting" in the start screen is not wired yet (shown as coming soon).
- `.xls` is unsupported; the Excel add-in and Google Sheets add-on in `addins/` do not work as shipped.
- The review store is single-user and local.

## 9. Candidate next steps (not built)

Read-only sheet viewer with changes highlighted; snapshot save/compare in the browser; notifications for
"Query modeller"; multi-reviewer roles; wiring the formatting option; a stricter sign-off mode that refuses
rejected or queried items.
