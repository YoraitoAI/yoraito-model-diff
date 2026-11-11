# YORAITO — Open-Source Finance Stack

## Concept Note (Expanded)

**Date**: November 11, 2026
**Version**: 2.0
**Status**: Active Development — 20 repos, 16+ micro-solutions, 12 PRs merged in yoraito-sync/yoraito-core

---

## Part 1: What We Are Doing

### Vision

Yoraito builds open-source alternatives to the tools accountants and finance teams overpay for. Each tool is standalone, free, and useful on its own — no forced linkage to any paid product.

The portfolio includes 16+ micro-solutions, each targeting a specific accounting/finance workflow:

| Product | Alternative to | Category | Status |
|---------|---------------|----------|--------|
| yoraito-recon | BlackLine | Account reconciliation | PRD complete, repo created |
| yoraito-evidence | — | Audit evidence packs | PRD complete, repo created |
| yoraito-expenses | Expensify | Expense management | PRD complete, repo created |
| yoraito-model-diff | — | Excel model diff | ✅ Built (140 tests, web app, MCP server) |
| yoraito-captable | Carta | Cap table management | PRD complete, repo created |
| yoraito-payables | Bill.com | AP automation | PRD complete, repo created |
| yoraito-revenue | Trullion | Revenue recognition (ASC 606) | PRD complete, repo created |
| yoraito-model | Mosaic/Cube/Datarails | FP&A modeling | PRD complete, repo created |
| yoraito-sync | LiveFlow | Accounting-to-spreadsheet sync | ✅ Built (215 tests, 4 new PRs merged) |
| yoraito-reporting | Fathom/Syft | Financial reporting & KPIs | PRD complete, repo created |
| yoraito-spend | Ramp | Spend management | PRD complete, repo created |
| yoraito-covenant | — | Covenant compliance | PRD complete, repo created |
| yoraito-lineage | — | Data lineage tracker | PRD complete, repo created |
| yoraito-billing | — | Contract-based billing | PRD complete, repo created |
| yoraito-cre | — | CRE property management | PRD complete, repo created |
| yoraito-dd | Finsider.ai / QoEAgent | Financial due diligence | PRD complete, repo created |
| yoraito-mcp | — | Finance MCP + skills | ✅ Built (aggregator PR merged) |
| yoraito-core | — | Shared connector library | ✅ Built (7 PRs merged, 7 connectors) |
| YoraitoWork | — | Accounting agent (open source) | Already exists |

### Architecture Principles

1. **No Postgres or SQLite** — All products use DuckDB + Parquet. No database setup required.
2. **No forced linkage** — Open-source tools are standalone. No artificial limits pushing to paid products.
3. **MIT license** — All open-source tools are MIT licensed.
4. **AI integration** — Embedded AI agent works with any model (local: Ollama, MLX, vLLM; cloud: OpenAI, Anthropic, Google, OpenRouter). "AI proposes, code executes" — no AI-generated numbers.
5. **Every number has a receipt** — Evidence trail for every calculation.
6. **Local-first** — All tools run locally. No cloud. No data leaves the machine.
7. **Two paid products** — yoraito-close (close management) and yoraito-erp (full ERP). Standalone, not built on top of open-source tools.

### Technology Stack

- **Language**: Python 3.11+
- **Data**: DuckDB + Parquet (no Postgres, no SQLite)
- **Excel**: openpyxl (read/write .xlsx)
- **Web**: FastAPI + single-page HTML/JS (port 17842)
- **MCP**: Model Context Protocol server (stdio transport)
- **AI**: OpenAI-compatible endpoints (auto-detects Ollama, OpenAI, Anthropic)
- **Installers**: Shell script (macOS/Linux), Batch (Windows), PyInstaller (in progress)
- **CI/CD**: GitHub Actions (lint + test on Linux + Windows)
- **Distribution**: GitHub Releases, pip, shell installer, Excel/Sheets add-ins

---

## Part 2: What Has Been Built (Current Status)

### yoraito-core — Shared Connector Library ✅

**Status**: 7 connectors built and merged, CI passing

| Connector | PR | Tests | Status |
|-----------|-----|-------|--------|
| QuickBooks Online | (base) | — | ✅ Working |
| Xero | core#8 | — | ✅ Working (reconnect fixed) |
| Zoho Books | (earlier) | — | ✅ Working |
| NetSuite | core#10 | 41 | ✅ Built (needs live testing + HTTPS relay) |
| Sage Accounting | core#13 | 31 | ✅ Built (needs live testing) |
| TallyPrime | core#14 | 33 | ✅ Built (needs live testing) |
| Base interface | (base) | — | ✅ |

**Additional features merged**:
- core#11: Windows timestamp fix (tzdata + pytz) — critical for Windows exe
- core#12: Chart-of-accounts mapping + multi-company consolidation
- core#9: CI on every PR (Linux + Windows)

**Total tests**: 168+ (core), passing on Linux and Windows

### yoraito-sync — Accounting-to-Spreadsheet Sync ✅

**Status**: 4 new PRs merged, 215 tests passing

| PR | What | Status |
|----|------|--------|
| #19 | Pin core at f6548ed (Windows date/time fix + Xero reconnect) | ✅ Merged |
| #20 | Windows build workflow (exe + Inno Setup installer) | ✅ Merged |
| #21 | Consolidation: COA mapping API, sync_coa_map MCP tool, group reports | ✅ Merged |
| #22 | Connect Tally, NetSuite, Sage from yoraito-sync | ✅ Merged |

**Additional features** (from earlier PRs):
- Zoho connector (PR #7) — merged
- Zoho sync support (PR #11) — merged
- 17+ templates (PRs #12, #13) — merged
- Packaging with GUI, tray, build scripts, add-in scaffolds (PR #14) — merged

**Windows installer**: Built with Inno Setup 6.7.3. Silent install/uninstall tested. 103 MB (installer) + 102 MB (app). Not code-signed (SmartScreen warning).

**Total tests**: 215 (sync), passing with #19, #21, #22 combined

### yoraito-model-diff — Excel Model Diff ✅

**Status**: 10 slices built, 140 tests passing, production-hardened

**What's built**:
- Cell-level diff (changed/added/removed/format)
- Formula analysis (parse, compare, extract references)
- Impact analysis (downstream dependents, ranges, cross-sheet, defined names)
- AI summaries (OpenAI, Anthropic, Ollama, Copilot — BYOAI)
- Diff reports (console, HTML, Markdown, JSON, PDF)
- Version history (DuckDB, per-file, save/diff/rollback/branch)
- Shifted reference detection (LCS-based, informational)
- Named range tracking (workbook + sheet-scoped)
- Google Sheets support (public + authenticated)
- MCP server (7 tools for AI agents)
- Web app (FastAPI, port 17842, single-page UI)
- Excel/Sheets add-ins (prototypes, marked "coming soon")

**Security hardening** (from Neeraj's PR):
- Path traversal fix (server-chosen filenames)
- CORS restricted to localhost
- XSS escaping in reports and web UI
- TrustedHostMiddleware
- Max upload size (50 MB default)
- Temp file cleanup

**Distribution**:
- Shell installer (macOS/Linux): `install.sh`
- Windows batch installer: `install.bat`
- PyInstaller: in progress (uvicorn frozen env issue)
- Excel/Sheets add-ins: prototypes

### yoraito-mcp — Finance MCP + Skills ✅

**Status**: Aggregator PR merged

- One MCP server for all installed Yoraito tools
- sync_* tools load into yoraito-mcp (from sync#17)
- AI server for every installed Yoraito tool

### PRs Merged (Total: 16)

**yoraito-core (7)**: #8, #9, #10, #11, #12, #13, #14
**yoraito-sync (8)**: #1-#10 (earlier), #15, #16, #17, #18, #19, #20, #21, #22
**yoraito-mcp (1)**: #1
**yoraito-model-diff (1)**: #1 (Neeraj's comprehensive fix)

### What Still Needs Work

| Item | Status | Blocker |
|------|--------|---------|
| CI on fork PRs | ⚠️ Needs admin setting | Enable "Run workflows from fork pull requests" |
| YORAITO_CORE_TOKEN secret | ✅ Done | Set with gh token |
| Code signing certificate | ⚠️ Needs purchase | $200-400/yr from CA |
| NetSuite HTTPS relay | ✅ Live | https://yoraitoai.github.io/netsuite-relay/ |
| Live account testing | ⚠️ Needs credentials | Tally, NetSuite, Sage test accounts |
| PyInstaller exe | ⚠️ In progress | uvicorn frozen env issue (Vyom solved for sync) |
| Excel/Sheets add-ins | ⚠️ Prototypes | Need real testing |
| Demo video | ⚠️ Not created | Script written, needs recording |
| Landing page | ⚠️ HTML ready | Needs GitHub Pages or hosting |

---

## Part 3: What It Will Achieve

### Brand
Establish Yoraito as the open-source finance stack — the "Plausible vs Google Analytics" of accounting tools. Free tools build trust before anyone sees a paid product.

### Trust
Accountants and PE finance teams try free tools, see the quality, and trust the brand. "AI proposes, code executes" answers the CFO's first question about AI. Every number has a receipt.

### Community
Real users filing issues, suggesting features, writing about it. Organic marketing that money can't buy. 16+ micro-solutions, each with a named owner and maintenance commitment.

### Organic Funnel
Users who've been using free tools for months naturally discover yoraito-close and yoraito-erp when they need orchestration. Not forced — earned. Free tools are standalone, not crippled demos.

### Trend-Riding
When a new AI trend emerges, we launch a new micro-solution under the Yoraito brand. The portfolio grows. The brand grows.

### PE Market Entry
PE-owned companies are the target — they have the pain (monthly close, reconciliation, audit scrutiny) and the budget for paid products later. yoraito-dd (financial due diligence) directly serves this market.

### AI Credibility
Every number has a receipt. Every write waits for approval. AI config is single-system (YORAITO_AI_* env vars). BYOAI — users bring their own model. This is the differentiator that makes AI trustworthy in finance.

---

## Part 4: What We Are NOT Doing

- **Not replacing the GL** (QuickBooks/Xero/NetSuite) — we replace the manual work around it
- **Not building a funnel** — free tools are standalone, not crippled demos
- **Not tying the brand to any single AI model** — works with any model, including local open-weight models
- **Not launching 30 tools at once** — 2-3 at a time, each with a named owner and maintenance commitment
- **Not claiming "first" or "fully autonomous"** — we claim what we can defend
- **Not forcing cloud** — everything runs locally. No data leaves the machine unless the user explicitly configures a cloud LLM.

---

## Part 5: First Wave (Launch Now)

1. **YoraitoWork** — accounting agent (already exists, open source)
2. **yoraito-recon** — reconciliation engine (build from scratch, 2-3 weeks)
3. **yoraito-evidence** — evidence pack generator (build from scratch, 2-3 weeks)

**Launch sequence**: 2-3 tools at a time, each with a named owner and maintenance commitment. Each tool ships with an embedded AI agent. Each tool has a PRD, a repo, and a test suite.

---

## Part 6: Distribution Strategy

### For Non-Technical Users (Accountants, PE Finance Teams)

1. **Shell installer** (macOS/Linux): `curl -sSL .../install.sh | bash`
2. **Windows batch installer**: `install.bat` (double-click)
3. **One-click exe** (in progress): PyInstaller + Inno Setup (Vyom has working example in yoraito-sync)
4. **Desktop app** (ideal end state): Tauri/Electron wrapping web app + Python backend

### For Technical Users

1. **pip install**: `pip install yoraito-model-diff[all]`
2. **From source**: `git clone` + `pip install -e ".[all]"`
3. **MCP server**: `yoraito-model-diff-mcp` for AI agents (Claude, Cursor, OpenCode)

### For Excel/Sheets Users

1. **Excel add-in**: Sideload manifest (prototype, marked "coming soon")
2. **Google Sheets add-on**: Copy-paste Apps Script (prototype, marked "coming soon")
3. **Web app**: Upload files at localhost:17842

### Port Configuration

- Default: 17842 (non-standard, unlikely to conflict)
- Configurable via `YORAITO_PORT` environment variable
- Configurable via `--port` CLI flag

---

## Part 7: AI Strategy

### BYOAI (Bring Your Own AI)

Users configure via environment variables:
- `YORAITO_AI_PROVIDER`: openai | anthropic | ollama | auto
- `YORAITO_AI_API_KEY`: API key (not needed for Ollama)
- `YORAITO_AI_BASE_URL`: Base URL (for local/cloud endpoints)
- `YORAITO_AI_MODEL`: Model name (auto-detects first installed Ollama model)
- `YORAITO_AI_TIMEOUT`: seconds to wait (default 120)

### Security
- Only `YORAITO_AI_*` variables are read
- `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` are deliberately ignored
- No data sent to third parties unless user explicitly configures a cloud LLM
- With no AI configured, a locally running Ollama is detected and its first model is used
- With no AI available, users get a plain count summary

### AI Boundary (Non-Negotiable)
- AI proposes, code executes. The AI agent never calculates numbers.
- No AI-generated numbers. Every number comes from code/SQL.
- Human approval for writes. AI proposes, human approves.
- Evidence trail. Every AI action is logged.

---

**Yoraito — Open-source finance stack with an AI agent on top.**
