# yoraito-model-diff: Detailed Build Plan

## Overview

**Product:** yoraito-model-diff
**Goal:** Diff two Excel/CSV financial models and show what changed (formulas, values, structure) in a readable format. Like `git diff` but for `.xlsx`.
**License:** MIT
**Storage:** DuckDB + Parquet (local-first)
**AI:** Embedded AI agent (proposes summaries, code calculates diffs)

## Vertical Slices

Each slice is independently testable and shippable. Build in order.

### Slice 0: Foundation (Day 1)
**Goal:** Project scaffold, dependencies, basic structure.

- Create `pyproject.toml` with dependencies (openpyxl, pandas, duckdb, fastapi, fastmcp)
- Create `src/yoraito_model_diff/` package structure
- Create `tests/` directory with conftest.py
- Set up yoraito-core dependency (storage, money, MCP scaffold)
- Create basic CLI: `yoraito-model-diff file_a.xlsx file_b.xlsx`
- Create basic README with usage

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx` prints "Files loaded" and exits.

### Slice 1: Excel Parser (Days 2-3)
**Goal:** Parse two Excel files into a normalized internal representation.

- Parse workbook: sheets, cells, formulas, values, formatting
- Handle: merged cells, hidden sheets, charts (metadata only)
- Handle: multiple sheets, named ranges
- Handle: CSV files (single sheet)
- Handle: .xlsx and .xls formats
- Validate: file integrity, readable format
- Store parsed models in DuckDB (for lineage/evidence)

**Data structure:**
- Cell: sheet, ref, value, formula, number_format, is_merged
- Sheet: name, cells (dict ref->Cell), dimensions, hidden
- Model: file_path, file_hash, sheets

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx` prints sheet names and cell counts for both files.

**Tests:**
- Parse simple workbook (1 sheet, 5 cells)
- Parse multi-sheet workbook
- Parse workbook with formulas
- Parse CSV file
- Handle merged cells
- Handle hidden sheets

### Slice 2: Cell-Level Diff (Days 4-5)
**Goal:** Compare every cell in every sheet and detect changes.

- Compare sheets: added, removed, renamed
- Compare cells within each sheet: changed, added, removed, unchanged
- Detect value changes (old value -> new value)
- Detect formula changes (old formula -> new formula)
- Detect format changes (number format, style)
- Handle shifted references (row/column inserted)
- Categorize changes: value_changed, formula_changed, added, removed, format_changed

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx` prints a summary of changes (X cells changed, Y added, Z removed).

**Tests:**
- Diff identical files (0 changes)
- Diff files with value changes
- Diff files with formula changes
- Diff files with added/removed cells
- Diff files with added/removed sheets
- Diff files with format changes

### Slice 3: Formula Analysis (Days 6-7)
**Goal:** Analyze formula changes and detect reference/function changes.

- Detect formula changes (e.g., =A1+B1 -> =A1*B1)
- Detect reference changes (e.g., =SUM(A1:A10) -> =SUM(A1:A12))
- Detect function changes (e.g., =AVERAGE() -> =MEDIAN())
- Flag: formula changed but value didn't (and vice versa)
- Extract cell references from formulas (for impact analysis)
- Parse nested functions (SUM, AVERAGE, IF, VLOOKUP, etc.)

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx --formulas` prints formula changes with details.

**Tests:**
- Detect simple formula change
- Detect reference range change
- Detect function change
- Detect formula change with no value change
- Parse complex nested formulas

### Slice 4: Impact Calculation (Days 8-9)
**Goal:** For each changed cell, find downstream dependents and calculate impact.

- Build dependency graph (which cells depend on which)
- For each changed cell, find all downstream dependents
- Calculate impact count (number of cells affected)
- Flag high-impact changes (>10 cells affected)
- Show impact chain: cell A -> cell B -> cell C

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx --impact` prints impact analysis for each changed cell.

**Tests:**
- Simple dependency (A1 -> B1)
- Chain dependency (A1 -> B1 -> C1)
- Multiple dependents (A1 -> B1, C1, D1)
- High-impact flag (>10 cells)
- No dependents (isolated change)

### Slice 5: AI Summary (Days 10-11)
**Goal:** AI reads the diff and explains what changed in plain English.

- Generate diff summary (text format for LLM)
- Send to LLM with system prompt: "Explain what changed in this financial model"
- LLM summarizes: "Revenue growth assumption changed from 5% to 7%, impacting revenue by +$2M"
- LLM flags: "3 new rows added to expense section"
- LLM notes: "Formula in cell D12 changed from SUM to AVERAGE"
- Works with any model (local or cloud)
- Fallback: if no model configured, skip AI summary

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx --ai-summary` prints AI explanation.

**Tests:**
- AI summary with mock LLM
- AI summary without model configured (fallback)
- AI summary with real LLM (integration test)

### Slice 6: Diff Report (Days 12-13)
**Goal:** Generate readable diff reports in multiple formats.

- Console output (colored, terminal-friendly)
- HTML report (side-by-side view, highlighted changes)
- Markdown report (for PR descriptions, documentation)
- PDF report (for audit/review)
- JSON export (for programmatic use)
- Summary: X cells changed, Y added, Z removed

**Deliverable:** `yoraito-model-diff a.xlsx b.xlsx --format html --out diff.html`

**Tests:**
- Console output format
- HTML report generation
- Markdown report generation
- JSON export
- PDF export

### Slice 7: Version History (Days 14-15)
**Goal:** Save model versions, track history, rollback.

- Save model version (like git commit with message)
- Version history (list all versions with timestamps)
- Diff between any two versions
- Rollback to previous version
- Branch models (scenario variants)
- Store in DuckDB (local, no git needed)

**Deliverable:** `yoraito-model-diff save model.xlsx --message "Updated growth rate"` and `yoraito-model-diff history model.xlsx`

**Tests:**
- Save version
- List versions
- Diff between versions
- Rollback
- Branch and merge

### Slice 8: MCP Integration (Days 16-17)
**Goal:** Expose diff operations as MCP tools.

- MCP server with tools: diff.compare, diff.summary, diff.impact, diff.export, diff.version, diff.rollback
- Skills: yoraito-model-diff.md (teaches AI agent the diff workflow)
- Integration with yoraito-core MCP scaffold
- Works with Claude, Cursor, OpenCode

**Deliverable:** `yoraito-model-diff mcp` starts MCP server on stdio

**Tests:**
- MCP tool discovery
- MCP tool execution
- Skill resource serving

### Slice 9: Google Sheets Support (Days 18-19)
**Goal:** Diff two Google Sheets (not just Excel files).

- Google Sheets API integration (read both sheets)
- Export Google Sheets to internal model format
- Diff between two Google Sheets
- Export Google Sheets to Excel for diffing
- OAuth flow for Google (desktop, PKCE)

**Deliverable:** `yoraito-model-diff --sheets "sheet1_url" "sheet2_url"`

**Tests:**
- Parse Google Sheets
- Diff two Google Sheets
- Export to Excel

### Slice 10: Polish & Launch (Days 20-21)
**Goal:** Package, document, and launch.

- README with usage, examples, screenshots
- Demo video (diff two models -> see changes)
- Blog post
- Publish to GitHub + npm (CLI: `npx yoraito-model-diff a.xlsx b.xlsx`)
- Add to openaltfinder.com

**Deliverable:** Published, documented, demo video

---

## Google Sheets Support: How It Works

### The question: "Will this work on Google Sheets?"

**Short answer: Yes, but differently.**

### Excel diff (primary)
- Parse .xlsx/.xls files directly with openpyxl
- Compare cell-by-cell
- Show diff in terminal, HTML, Markdown, PDF
- No internet required

### Google Sheets diff (secondary)
- Read both sheets via Google Sheets API
- Convert to internal model format
- Run the same diff engine
- Show diff in terminal, HTML, Markdown, PDF
- Requires Google OAuth (desktop flow, PKCE)

### How Google Sheets diff works

```
[ Google Sheet A ]     [ Google Sheet B ]
       |                      |
       | 1. Google Sheets API (read both)
       v                      v
[ Internal Model Format ]  [ Internal Model Format ]
       |                      |
       | 2. Same diff engine
       v                      v
[ Diff Result ]
       |
       | 3. Console / HTML / Markdown / PDF / JSON
       v
[ Diff Report ]
```

### Google Sheets limitations
- **No formulas in API response** -- Google Sheets API returns values, not formulas. We can't diff formulas, only values.
- **No formatting info** -- API doesn't return cell formatting (number format, style, etc.)
- **Rate limits** -- 100 requests per 100 seconds per user
- **Requires OAuth** -- user must authenticate with Google

### Recommended approach
1. **v1:** Excel-only diff (full feature set: values, formulas, formatting, impact analysis)
2. **v2:** Google Sheets diff (values only, no formulas/formatting)
3. **v3:** Google Sheets add-on (compare two sheets in-browser)

### Google Sheets add-on (future)
A Google Sheets add-on that:
- Takes two sheet URLs
- Reads both via Sheets API
- Runs the diff
- Shows results in a sidebar
- Highlights changed cells in both sheets

This is similar to the sync add-on but for diffing instead of syncing.

---

## Technical Architecture

### Stack
- **Backend:** Python (FastAPI) -- Excel parsing is Python-native
- **Excel Parsing:** openpyxl (MIT) -- read .xlsx/.xls
- **CSV Parsing:** pandas (BSD) -- read .csv
- **Diff Engine:** Custom Python (cell-level comparison)
- **Formula Analysis:** openpyxl (formula extraction) + custom parser
- **Impact Calculation:** Custom Python (dependency graph)
- **AI Summary:** LLM (local or cloud) reads diff, explains changes
- **Frontend:** React + Tailwind (optional web UI)
- **MCP Server:** Python (FastMCP)
- **Desktop Wrapper (Optional):** Tauri v2
- **Google Sheets:** Google Sheets API v4 (for Google Sheets diff)

### Storage
- DuckDB (local, on Parquet files) -- for version history
- No cloud dependency
- No per-user fees

### AI Integration
- Works with any model (local or cloud)
- AI proposes summaries, code calculates diffs
- No AI-generated diff results
- Fallback: if no model configured, skip AI summary

---

## Success Metrics
- 500 GitHub stars in first month
- 50 active users (analysts and developers)
- 5 blog posts / demo videos / community mentions
- Viral potential: "I diffed two Excel files and it worked" tweet

## What We're NOT Building
- No Excel editor (use Excel for that)
- No accounting (use QBO/Xero for that)
- No ERP (that's yoraito-erp's job)
- No AI that calculates diffs (code does that, AI summarizes)
- No real-time collaboration (single-user first)
- No mobile app (CLI + web first)
- No cloud storage (local-first)

## Existing Open-Source to Extend (VERIFIED)

| Project | License | Stars | Last Updated | What it does | Usable? |
|---|---|---|---|---|---|
| ExcelDiffer | Apache-2.0 | 39 | Aug 2026 | Excel comparator (PyQt5) | Yes - Apache-2.0, usable |
| excel-diff-checker | Apache-2.0 | 7 | Oct 2026 | Excel diff (Java, Apache POI) | Yes - Apache-2.0, usable |
| excel_diff (russlamb) | No license | 4 | Feb 2025 | CLI Excel/CSV diff | No (no license) |

### Build approach
Build from scratch. Study ExcelDiffer (Apache-2.0) and excel-diff-checker (Apache-2.0) for diff algorithm patterns. Credit upstream in README.

---

## 10-Day Build Plan

| Days | Focus |
|---|---|
| 1 | Project scaffold, dependencies, basic CLI |
| 2-3 | Excel parser (openpyxl, multi-sheet, formulas, merged cells) |
| 4-5 | Cell-level diff engine (value, formula, format changes) |
| 6-7 | Formula analysis (reference changes, function changes, impact calculation) |
| 8 | AI summary (LLM reads diff, explains in plain English) |
| 9 | Diff report (console, HTML, Markdown, JSON, PDF) |
| 10 | Polish: version history, MCP integration, README, demo video, publish |

If time slips, cut in this order: PDF export, version history, MCP integration. **Do not cut the diff engine or AI summary**, since they carry the differentiation.