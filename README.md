# PRD: yoraito-model-diff

## Overview

**Product:** yoraito-model-diff
**Alternative to:** (no direct competitor — Excel diff is manual)
**Category:** Financial Model Version Control
**License:** MIT (open source)
**Status:** Draft
**Target Release:** v1.0.0

## Product Vision

yoraito-model-diff is an open-source tool that diffs two Excel financial models and shows what changed (formulas, values, structure) in a readable format. Like `git diff` but for `.xlsx`. Every change has a source, a timestamp, and an explanation.

## Primary Value Proposition

- **Git for Excel:** Version control for financial models. Save, diff, rollback.
- **Readable Diffs:** Not just "cell B12 changed from 5 to 7" — "Revenue growth assumption changed from 5% to 7%, impacting revenue by +$2M."
- **AI Summaries:** AI reads the diff and explains what changed in plain English.
- **No Cloud:** Models stay on your machine. No upload to cloud services.
- **No Per-User Fees:** Free and open source.

## AI Integration (Embedded AI Agent)

### What is the AI Agent?

The AI agent is the embedded intelligence layer that ships with every Yoraito micro-solution. It is not a separate product — it is the intelligence layer inside each tool. AI helps users interact with the tool through natural language, proposes actions, explains results, and guides workflows.

### Model Flexibility

The AI agent works with **whatever model the user has configured**:
- **Local models:** Ollama, MLX (Apple Silicon), vLLM, llama.cpp
- **Cloud models:** OpenAI, Anthropic, Google, OpenRouter, or any OpenAI-compatible endpoint
- **No model lock-in:** The user chooses. AI adapts to the model's capabilities.

### How AI is Embedded

- **In-app chat panel:** A sidebar or floating chat widget in the web UI
- **MCP server:** The AI agent can be invoked via MCP from any AI client (Claude, Cursor, OpenCode)
- **CLI:** The AI agent can be invoked from the command line for scripting and automation
- **Context-aware:** The AI agent has access to the app's data, state, and available operations

### AI Boundary (Non-Negotiable)

- **AI proposes, code executes.** The AI agent never calculates numbers. It proposes actions, suggests categorizations, drafts explanations. The deterministic code executes.
- **No AI-generated numbers.** Every number in the output comes from code/SQL, not from the LLM.
- **Human approval for writes.** The AI agent can propose writes but a human must approve before execution.
- **Evidence trail.** Every AI action is logged with: input, proposed action, approval status, execution result.

### AI Capabilities

The AI agent can:
- Answer questions about the data
- Propose actions ("I found 3 unmatched items. Want me to suggest matches?")
- Guide workflows ("To reconcile, first upload your bank statement, then...")
- Explain results ("Revenue was 12% over budget because of 3 large deals in Q3")
- Draft reports ("Here is a draft variance commentary for the board pack")
- Invoke MCP tools on behalf of the user

The AI agent cannot:
- Calculate numbers (code does that)
- Approve its own actions (human does that)
- Modify data without approval (trust rail enforces this)
- Access data outside the app's scope

### Technical Implementation

- **Model configuration:** Environment variable or config file. Supports any OpenAI-compatible endpoint.
- **Prompt management:** System prompt + app-specific context (data schema, available tools, current state)
- **Tool calling:** The AI agent invokes MCP tools via the app's MCP server
- **Streaming:** Responses stream to the UI for real-time feedback
- **Fallback:** If no model is configured, AI features are disabled but the app works normally

### AI Agent in the Architecture

The AI agent sits alongside the core engine, not on top of it:

```
+-----------------------------------------------------------------------------+
|                    APP ARCHITECTURE WITH AI AGENT                            |
+-----------------------------------------------------------------------------+

  +-------------------+     +-------------------+     +-------------------+
  |   Core Engine     |     |   AI Agent        |     |   MCP Server      |
  |   (deterministic) |<--->|   (proposes)      |<--->|   (tools)         |
  +-------------------+     +-------------------+     +-------------------+
         |                          |                          |
         v                          v                          v
  +-----------------------------------------------------------------------------+
  |                    LOCAL STORAGE (DuckDB on Parquet)                         |
  +-----------------------------------------------------------------------------+
```

The AI agent reads from storage, proposes actions, and invokes MCP tools. The core engine executes. Storage is the single source of truth.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         YORAITO-MODEL-DIFF ARCHITECTURE                     │
└─────────────────────────────────────────────────────────────────────────────┘

  ┌───────────────────────┐     ┌───────────────────────┐
  │ Model A (.xlsx)       │     │ Model B (.xlsx)       │
  └───────────┬───────────┘     └───────────┬───────────┘
              │                              │
              ▼                              ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│               LOCAL RUNTIME (Python FastAPI)                                │
│                                                                             │
│ ┌───────────────────┐    ┌────────────────────┐    ┌─────────────────────┐ │
│ │ Excel Parser      │    │ Diff Engine        │    │ AI Summarizer       │ │
│ │ (openpyxl)        │    │ (cell-level diff)  │    │ (plain English)     │ │
│ └───────────────────┘    └────────────────────┘    └─────────────────────┘ │
│ ┌───────────────────┐    ┌────────────────────┐    ┌─────────────────────┐ │
│ │ Formula Analyzer  │    │ Impact Calculator  │    │ Report Generator    │ │
│ │ (formula changes) │    │ (downstream impact)│    │ (HTML/Markdown)     │ │
│ └───────────────────┘    └────────────────────┘    └─────────────────────┘ │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         LOCAL STORAGE (DuckDB on Parquet)                   │
│ path: ~/.yoraito-model-diff/data/                                           │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         MCP SERVER (localhost)                              │
│ Exposes diff operations as MCP tools with skills                           │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                    ┌───────────────────┴───────────────────┐
                    ▼                                       ▼
┌──────────────────────────────────────┐┌─────────────────────────────────────┐
│ Web UI (React + Tailwind)            ││ CLI / MCP Client                    │
│ (Browser-based, local)               ││ (Claude, Cursor, OpenCode)          │
└──────────────────────────────────────┘└─────────────────────────────────────┘
```

## Existing Open-Source to Extend (VERIFIED)

| Project | License | Stars | Last Updated | What it does | Usable? |
|---|---|---|---|---|---|
| ExcelDiffer | Apache-2.0 | 39 | Aug 2026 | Excel comparator (PyQt5) | Yes - Apache-2.0, usable |
| excel-diff-checker | Apache-2.0 | 7 | Oct 2026 | Excel diff (Java, Apache POI) | Yes - Apache-2.0, usable |
| excel_diff (russlamb) | No license | 4 | Feb 2025 | CLI Excel/CSV diff | No (no license) |

### Build approach
Build from scratch, but study ExcelDiffer (Apache-2.0) and excel-diff-checker (Apache-2.0) for diff algorithm patterns. Credit upstream in README.

---

## Core Functional Requirements

### 1. Model Import
- Import two Excel (.xlsx/.xls) or CSV files
- Parse: sheets, cells, formulas, values, formatting, named ranges
- Handle: merged cells, hidden sheets, charts (metadata only)
- Validate: file integrity, readable format

### 2. Cell-Level Diff
- Compare every cell in every sheet
- Detect: value changes, formula changes, format changes, added/removed cells
- Categorize: changed, added, removed, unchanged
- Handle: cell references that shifted (row/column inserted)

### 3. Formula Analysis
- Detect formula changes (e.g., `=A1+B1` → `=A1*B1`)
- Detect reference changes (e.g., `=SUM(A1:A10)` → `=SUM(A1:A12)`)
- Detect function changes (e.g., `=AVERAGE()` → `=MEDIAN()`)
- Flag: formula that changed but value didn't (and vice versa)

### 4. Impact Calculation
- For each changed cell, find downstream dependents
- Calculate: "Changing this cell affects 15 other cells"
- Show impact chain: cell A → cell B → cell C
- Flag: high-impact changes (affects >10 cells)

### 5. AI Summary
- AI reads the diff and explains in plain English
- "Revenue growth assumption changed from 5% to 7%, impacting revenue by +$2M and net income by +$500K"
- "3 new rows added to the expense section"
- "Formula in cell D12 changed from SUM to AVERAGE"

### 6. Diff Report
- Side-by-side view: old vs. new
- Highlighted changes (color-coded: green=added, red=removed, yellow=changed)
- Summary: X cells changed, Y added, Z removed
- Export to HTML/Markdown/PDF

### 7. Version History (optional)
- Save model versions (like git commits)
- Track: who changed what, when
- Rollback to previous version
- Branch models (scenario variants)

### 8. Evidence
- Every diff has: source files, hashes, changes, timestamp
- Exportable diff report for audit/review

## User Journeys

### Journey 1: Diff two models
1. Analyst has "model_v1.xlsx" and "model_v2.xlsx"
2. Opens yoraito-model-diff
3. Uploads both files
4. System parses both models
5. System shows diff: 12 cells changed, 3 added, 1 removed
6. Analyst reviews: "Revenue growth 5% → 7%, expense ratio 30% → 28%"
7. AI summarizes: "Revenue assumption increased, expense ratio decreased. Net impact: +$1.5M revenue, +$300K net income"
8. Analyst exports diff report (HTML)

### Journey 2: Review changes before approval
1. Junior analyst makes changes to model
2. Senior analyst opens yoraito-model-diff
3. Uploads original and modified
4. System shows all changes with impact
5. Senior analyst sees: "This change affects 15 downstream cells"
6. Senior analyst approves or rejects
7. If approved: save as new version

### Journey 3: Audit trail
1. Auditor asks: "What changed in the model between Q2 and Q3?"
2. Finance opens yoraito-model-diff
3. Uploads Q2 model and Q3 model
4. System shows all changes with timestamps
5. Auditor verifies: each change has a source and explanation
6. Auditor confirms: model changes are documented and traceable

### Journey 4: CLI usage
1. Developer runs: `yoraito-model-diff model_v1.xlsx model_v2.xlsx`
2. System outputs diff to terminal (colored)
3. Developer pipes to file: `yoraito-model-diff a.xlsx b.xlsx > diff.md`
4. Developer includes diff in PR description

---

## Technical Architecture Specifications

### Technology Stack

- **Backend:** Python (FastAPI) — Excel parsing is Python-native
- **Excel Parsing:** openpyxl (MIT)
- **Diff Engine:** Custom Python (cell-level comparison)
- **Formula Analysis:** openpyxl (formula extraction) + custom parser
- **AI Summary:** LLM (local or cloud) reads diff, explains changes
- **Frontend:** React + Tailwind
- **MCP Server:** Python (FastMCP)
- **Desktop Wrapper (Optional):** Tauri v2

### Data Schema

```sql
CREATE TABLE model_diffs (
    id TEXT PRIMARY KEY,
    file_a TEXT NOT NULL,
    file_b TEXT NOT NULL,
    hash_a TEXT NOT NULL,
    hash_b TEXT NOT NULL,
    total_changes INTEGER NOT NULL,
    cells_changed INTEGER NOT NULL,
    cells_added INTEGER NOT NULL,
    cells_removed INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE cell_changes (
    id TEXT PRIMARY KEY,
    diff_id TEXT REFERENCES model_diffs(id),
    sheet TEXT NOT NULL,
    cell_ref TEXT NOT NULL, -- e.g., "B12"
    change_type TEXT NOT NULL, -- changed, added, removed, format_changed
    old_value TEXT,
    new_value TEXT,
    old_formula TEXT,
    new_formula TEXT,
    impact_count INTEGER DEFAULT 0, -- number of downstream cells affected
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE diff_summaries (
    id TEXT PRIMARY KEY,
    diff_id TEXT REFERENCES model_diffs(id),
    summary TEXT NOT NULL, -- AI-generated plain English summary
    key_changes JSON NOT NULL, -- array of key changes
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Data Flow

```
[ Model A (.xlsx) ]     [ Model B (.xlsx) ]
       │                      │
       │ 1. Upload both files
       ▼                      ▼
[ Excel Parser (openpyxl) ]
       │
       │ 2. Parse: sheets, cells, formulas, values, formatting
       ▼
[ Diff Engine ]
       │
       │ 3. Compare every cell in every sheet
       │ 4. Detect: value changes, formula changes, format changes, added/removed
       ▼
[ Formula Analyzer ]
       │
       │ 5. Detect formula changes, reference changes, function changes
       ▼
[ Impact Calculator ]
       │
       │ 6. For each changed cell, find downstream dependents
       │ 7. Calculate impact count
       ▼
[ AI Summarizer ]
       │
       │ 8. Read diff, explain in plain English
       ▼
[ DuckDB Storage ]
       │
       │ 9. Store diff + cell changes + summary
       ▼
[ MCP Server ]
       │
       │ 10. Expose as MCP tools for AI agents
       ▼
[ Report Generator ]
       │
       │ 11. Side-by-side view, highlighted changes, summary
       ▼
[ Export ]
       │
       │ 12. HTML/Markdown/PDF
```

## Security & Data Compliance

- **Local-First:** Models stay on your machine. No cloud upload.
- **Zero Telemetry:** No usage data collected or transmitted.
- **No Cloud Dependency:** Works fully offline.
- **Data Ownership:** Files are the single source of truth.
- **AI Boundary:** AI summarizes diffs. Code calculates diffs. No AI-generated changes.

## MCP Tools

- `modeldiff.compare` — diff two Excel/CSV models
- `modeldiff.summary` — get AI summary of changes
- `modeldiff.impact` — get impact analysis for a changed cell
- `modeldiff.export` — export diff report (HTML/Markdown/PDF)
- `modeldiff.version` — save model version
- `modeldiff.rollback` — rollback to previous version

## Skills

- `yoraito-model-diff.md` — teaches AI agent the diff workflow: upload two models → compare → review changes → get AI summary → export report

## Development Roadmap

### Phase 1: Core
- [ ] Data model + DuckDB schema
- [ ] Excel/CSV import (openpyxl)
- [ ] Cell-level diff engine
- [ ] Formula change detection

### Phase 2: Analysis
- [ ] Impact calculation (downstream dependents)
- [ ] AI summary (plain English explanation)
- [ ] Side-by-side view (web UI)

### Phase 3: Polish
- [ ] Version history (save, diff, rollback)
- [ ] Export (HTML/Markdown/PDF)
- [ ] MCP server + skills

### Phase 4: Launch
- [ ] README + documentation
- [ ] Demo video
- [ ] Blog post
- [ ] Publish to GitHub + npm (CLI: `yoraito-model-diff a.xlsx b.xlsx`)

## Success Metrics
- 500 GitHub stars in first month
- 50 active users (analysts and developers)
- 5 blog posts / demo videos / community mentions

## What We're NOT Building
- No Excel editor (use Excel for that)
- No accounting (use QBO/Xero for that)
- No ERP (that's yoraito-erp's job)
- No AI that calculates diffs (code does that, AI summarizes)
- No real-time collaboration (single-user first)
- No mobile app (CLI + web first)
- No cloud storage (local-first)
