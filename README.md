<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/model-diff-lockup-paper-transparent.svg">
    <img alt="model diff" src="branding/model-diff-lockup-ink-transparent.svg" width="340">
  </picture>
</p>

# yoraito-model-diff

**Git for Excel.** Diff two Excel/CSV financial models and see what changed — values, formulas, structure, named ranges — in a readable format. Every change has a source, a timestamp, and an explanation.

Like `git diff` but for `.xlsx`. Every number has a receipt.

## Features

How it fits together, what a reviewer sees and what happens after: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

- **Cell-level diff** — Compare every cell across two models
- **Formula analysis** — Detect formula changes, dependency impact
- **Header-aware matching** — Finds each sheet's header row (below title blocks, year/period headers, bold or filled rows) and matches columns by header text, ignoring case, spacing and punctuation, so an inserted column plus a retyped header no longer pairs the wrong columns. Sheet renames are recognised even when rows were also added or deleted
- **Inserted rows and columns** — Real 2D alignment: an inserted row is one structural event, not hundreds of "changed" cells; formulas are compared in relative form so a formula that moved with its row is not a change
- **Classify, group, rank** — Every change says why it changed and how much it matters (impact-based severity); related changes are grouped per row and ranked high-first for review
- **Sanity checks** — Flags `#REF!` formulas, formulas reading blank newly-inserted lines, and formula edits that did not move the value
- **Review workflow with sign-off** — Every item (changed cell, inserted/deleted row or column, added/removed/renamed sheet) must be accepted, queried or rejected before sign-off; sign off with a tamper-evident HMAC signature, export/import the review as a JSON package (`yoraito-model-diff review …`)
- **New web UI** — React app (start → review → sign-off) served locally at `http://localhost:17842`; rebuild it with `npm run build` in `webui/` (a prebuilt copy is included)
- **Named range tracking** — Added, removed, and changed named ranges
- **Impact analysis** — Downstream dependents of changed cells
- **AI summaries (off by default)** — Configure a local Ollama model or a cloud provider in the in-app **AI settings** (or with `YORAITO_AI_*` for the CLI/MCP). A running Ollama alone never turns it on. Every sentence cites the cells it describes, and the reply is checked against the diff: unknown citations are marked `[unverified]` and numbers that appear nowhere in the diff are flagged. The UI shows the exact prompt text that was sent alongside the summary.
- **AI chat assistant (off by default)** — A small chat at the bottom right once you switch AI on. It answers about your comparisons and about how to use the app, using only the parts of your result and the app's built-in help that match the question, says what each answer was based on, and flags any cell it names that is not in the data. How it works, step by step: [`docs/AI_ASSISTANT.md`](docs/AI_ASSISTANT.md).
- **Version history** — Save, diff, rollback, and branch models (DuckDB, one history per file). Rollback updates the history only; it does not rewrite your file
- **Multiple export formats** — Console, HTML, Markdown, JSON, PDF
- **MCP server** — Expose all operations as MCP tools for AI agents
- **Google Sheets support** — Diff Google Sheets by values (public sheets: first tab only; no formulas)
- **Local-first** — Models stay on your machine. No cloud upload. (If you configure a cloud LLM for AI summaries, the changed cell values in the summary prompt are sent to that provider.)

## Quick Start

### Download (Windows, no Python needed)

Get `Yoraito-Setup-<version>.exe` from the [Releases](https://github.com/YoraitoAI/yoraito-model-diff/releases)
page, run it, and open **Yoraito** from the Start menu. It opens in its own window (not in your browser). Step-by-step
guide for non-developers: [`docs/INSTALL_WINDOWS.md`](docs/INSTALL_WINDOWS.md); how the app is built:
[`docs/DESKTOP.md`](docs/DESKTOP.md). The installer is built automatically from a tagged release
(`.github/workflows/release.yml`), installed and started once in CI before it is published, and comes with a SHA-256
checksum. It is not code-signed yet, so Windows shows a one-time "Windows protected your PC" screen (More info, then
Run anyway).

### Download (macOS, Apple silicon)

Get `yoraito-model-diff-macos-arm64.zip` from the same [Releases](https://github.com/YoraitoAI/yoraito-model-diff/releases)
page, unzip it, and double-click `Yoraito Model Diff.command`. If macOS blocks it, right-click the file, choose
**Open**, then **Open** again. The build is unsigned and not notarized yet. Step-by-step:
[`docs/INSTALL_MACOS.md`](docs/INSTALL_MACOS.md).

### Claude Desktop

The `.mcpb` extension from the [extension-v0.1.2 release](https://github.com/YoraitoAI/yoraito-mcp/releases/tag/extension-v0.1.2)
runs the MCP server locally for Claude Desktop. Double-click the bundle for macOS or Windows, click **Install**, then
ask Claude to compare two files. The files stay on your computer; Claude receives the tool result when you ask for a
comparison. The same bundle is the distribution point for the other Yoraito MCP packs as they ship.

### Excel add-in

The hosted Excel add-in is a separate option. It reads the open workbook and the file you choose, sends both to
Yoraito's server for one comparison, and deletes them immediately. For local-only processing, use the desktop app.
Download the manifest and see the current status on the [Model Diff Labs page](https://yoraito.ai/labs/model-diff).

### Install (developers)

The package is not on PyPI yet, so install from source:

```bash
git clone https://github.com/YoraitoAI/yoraito-model-diff.git
cd yoraito-model-diff
pip install -e ".[all]"   # or ".[web,ai,pdf,sheets]" to pick extras
```

### CLI

```bash
# Basic diff
yoraito-model-diff a.xlsx b.xlsx

# Show formula changes
yoraito-model-diff a.xlsx b.xlsx --formulas

# Show impact analysis
yoraito-model-diff a.xlsx b.xlsx --impact

# Show structural changes (inserted/deleted/moved rows and columns)
yoraito-model-diff a.xlsx b.xlsx --shifts

# AI summary
yoraito-model-diff a.xlsx b.xlsx --ai-summary

# Export to HTML
yoraito-model-diff a.xlsx b.xlsx --format html --out diff.html

# Export to Markdown
yoraito-model-diff a.xlsx b.xlsx --format markdown --out diff.md

# Export to JSON
yoraito-model-diff a.xlsx b.xlsx --format json --out diff.json

# Export to PDF
yoraito-model-diff a.xlsx b.xlsx --format pdf --out diff.pdf

# The new file with the changes painted in, like a git diff (green added, amber changed, red removed;
# hover a cell for what it was; the first sheet lists every change)
yoraito-model-diff a.xlsx b.xlsx --format excel --out changes.xlsx
```

In the web app, **Compare Versions** opens that file in Excel straight away; save it from Excel with File > Save As.
Clicking an earlier comparison in the list opens a small panel with two choices, **Open in Excel** and **Open in
Google Sheets** (Sheets cannot read a file from your computer by itself, so this downloads it and opens Sheets to
import it: File > Import > Upload; that import is the only step that sends the file to Google). Each comparison keeps
a private copy of the two files next to its database (`review_files/`, or `YORAITO_REVIEW_FILES`) so this works any
time; delete that folder to remove them. The web app has no review or sign-off screen; that workflow (decisions,
sign-off, verification) is still available from the command line (`yoraito-model-diff review ...`) and the API.

### Version History

```bash
# Save a version
yoraito-model-diff save model.xlsx -m "Q3 update" --author "analyst"

# View history
yoraito-model-diff history model.xlsx

# Diff two versions
yoraito-model-diff vdiff model.xlsx <version_a> <version_b>

# Rollback
yoraito-model-diff rollback model.xlsx <version_id>

# Create branch
yoraito-model-diff branch model.xlsx scenario-a
```

### Review workflow

```bash
# Start a review of a diff
yoraito-model-diff review start a.xlsx b.xlsx
# → Review started: r20261112-7bddc0

# Decide on a change or row group by id (approved / rejected / needs_info / skipped)
yoraito-model-diff review decide r20261112-7bddc0 c3 approved --comment "matches signed-off budget"
yoraito-model-diff review decide r20261112-7bddc0 g1 approved

# Sign off once every change has a decision, then check integrity later
yoraito-model-diff review sign r20261112-7bddc0 --reviewer amy
yoraito-model-diff review verify r20261112-7bddc0

# Carry a review to another machine or store
yoraito-model-diff review export r20261112-7bddc0 review.json
yoraito-model-diff review import review.json
```

Reviews are stored locally in `reviews.db` (override with `YORAITO_REVIEW_DB`). The signature is
tamper evidence: `verify` fails if the report or any decision is altered after sign-off.

### Google Sheets

```bash
# Diff two Google Sheets by link (public sheets need no setup)
yoraito-model-diff --sheets <url_a> <url_b>
```

Private sheets: install the extra (`pip install "yoraito-model-diff[sheets]"`) and set
`YORAITO_GOOGLE_CREDENTIALS` to the path of a service-account JSON file **on the machine running the
tool**. The path is read only from this environment variable, never from a web request, CLI argument or
MCP call. Share the sheet with the service account's email.

### Web App (Local)

```bash
# Start the local web app (opens browser at localhost:17842)
yoraito-model-diff-web

# Or via CLI
yoraito-model-diff web

# Custom port
yoraito-model-diff web --port 9000
# or
YORAITO_PORT=9000 yoraito-model-diff-web
```

Upload two files in the browser, see the diff, export reports. 100% local — no cloud.

### Excel Add-in — coming soon (prototype, not working yet)

> The files in `addins/excel/` are an early prototype. The manifest points at an HTTPS page the local server does not serve. Don't rely on it yet.

Intended flow:

1. Start the local server: `yoraito-model-diff-web`
2. Sideload the add-in from `addins/excel/manifest.xml`
3. Click "Compare Models" in the Excel ribbon
4. Select a second file → diff runs locally

### Google Sheets Add-in — coming soon (prototype, not working yet)

> Apps Script runs on Google's servers and cannot reach `localhost`, so `addins/googlesheets/Code.gs` cannot work as designed. Use the web app's "Google Sheets Comparison" box instead.

Intended flow:

1. Start the local server: `yoraito-model-diff-web`
2. Add the script from `addins/googlesheets/Code.gs` to your sheet
3. Use menu: yoraito-model-diff > Compare with Another Sheet

### MCP Server

```bash
# Run as MCP server (stdio)
yoraito-model-diff-mcp
```

Add to your MCP client config:

```json
{
  "mcpServers": {
    "yoraito-model-diff": {
      "command": "yoraito-model-diff-mcp"
    }
  }
}
```

model-diff is also a `yoraito-mcp` pack (`modeldiff`). When `yoraito-mcp` and model-diff are installed in the same
Python environment, one MCP server serves the same `modeldiff_*` tools next to the other Yoraito tools, with one
audit log. The standalone `yoraito-model-diff-mcp` command above is unchanged.

**Hosted files (Claude.ai web).** A hosted server cannot read the user's disk. With `YORAITO_MCP_HOSTED=1`,
`file_a` and `file_b` may be HTTPS URLs (for example signed SharePoint, Drive or S3 links): the server downloads
each to a temporary file, refuses private or local hosts, caps the size at 200 MB, compares, and deletes it.
Local paths are refused in that mode unless `YORAITO_MCP_ROOTS` lists the folders that may be read (separated by
the platform's path separator). `modeldiff_export` returns the report instead of writing a file when hosted.

## Yoraito for Claude Desktop

Download `yoraito-0.1.0.mcpb` from the [Claude Desktop release](https://github.com/YoraitoAI/yoraito-model-diff/releases/tag/claude-v0.1.0), double-click it, and click **Install**. The model-diff engine and the files stay on your computer; Claude receives the tool result when you ask about a comparison.

Then ask: “Compare the two files in this folder and tell me what changed.”

## MCP Tools

| Tool | Description |
|------|-------------|
| `modeldiff_compare` | Diff two models, returns JSON summary |
| `modeldiff_compare_folder` | Compare the two files in one folder (older first) |
| `modeldiff_summary` | Human-readable summary with optional AI |
| `modeldiff_impact` | Downstream impact of a changed cell |
| `modeldiff_export` | Export report (markdown/html/json/pdf) |
| `modeldiff_version` | Save model version |
| `modeldiff_rollback` | Rollback to previous version |
| `modeldiff_compare_sheets` | Diff two Google Sheets |

## AI Integration

In the web or desktop app, open **AI settings** in the sidebar to choose a provider: local Ollama, OpenAI / an
OpenAI-compatible server, OpenRouter, or Anthropic (Claude), with an optional model and API key (OpenRouter has no
default model: you choose one). Settings are saved only on this
computer (`ai-settings.json` next to the reviews database); the API key is never shown again. AI stays off until you
choose a provider.

**AI assistant (chat).** Once a provider is set, the **AI assistant** switch in the sidebar shows a small round button
at the bottom right. It opens a chat where you can ask about the current comparison (summarize the report, the riskiest
changes, which formulas changed, how to read the Excel output) and your recent comparisons. It uses the same AI settings,
starts **off** every time the app opens, and **What is shared?** in the chat shows the exact text each question sends
(comparison details, never the workbook files). With a local Ollama model nothing leaves the computer.

For the CLI and MCP server, environment variables also work:

```bash
export YORAITO_AI_PROVIDER=openai   # or ollama, anthropic
export YORAITO_AI_API_KEY=sk-...
export YORAITO_AI_BASE_URL=https://api.openai.com/v1  # or any compatible endpoint
export YORAITO_AI_MODEL=gpt-4o  # or any model

yoraito-model-diff a.xlsx b.xlsx --ai-summary
```

Supports local models (Ollama, MLX, vLLM, llama.cpp) and cloud providers (OpenAI, Anthropic, compatible endpoints).
All providers use plain HTTP, so no extra SDK packages are needed in the downloaded app.

- Only saved AI settings and the `YORAITO_AI_*` variables are read. `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` are deliberately ignored, so a key in your shell can never silently send model data to a cloud provider.
- **AI is off unless you configure a provider** in AI settings (or with `YORAITO_AI_PROVIDER`, or `YORAITO_AI_API_KEY`/`YORAITO_AI_BASE_URL` for the CLI/MCP). A running Ollama is shown as *available* in the UI but is never used until you opt in. Set the provider to Ollama to use its first installed model (or pick one with the model field / `YORAITO_AI_MODEL`).
- Summaries are audited: every sentence must cite the cells it describes, and numbers that appear nowhere in the diff are flagged.
- `YORAITO_AI_TIMEOUT` (seconds, default 120) controls how long to wait; slow local models may need more.
- With no AI configured you get a plain count summary instead.

## Architecture

- **Parser**: openpyxl for Excel, csv module for CSV, gspread for Google Sheets
- **Diff engine**: Cell-level comparison with formula, value, and format tracking
- **Shift detection**: LCS-based 2D diff for row/column insertions
- **Version storage**: DuckDB, one `.<name>.model-diff-versions.duckdb` file next to each model
- **MCP server**: Python (mcp library), stdio transport
- **AI**: Optional, works with any OpenAI-compatible endpoint

## Known limitations

- **Formulas, not results.** Workbooks are read with formulas, not Excel's cached results. If an input changes, cells that merely depend on it are *not* listed as changed; use `--impact` to see what depends on a change.
- Impact analysis follows cell, range, cross-sheet and defined-name references; it does not understand `INDIRECT`/`OFFSET` or structured table references.
- Only `.xlsx` and `.csv` are supported (save legacy `.xls` as `.xlsx` first). CSV values are read as text, so comparing a CSV with an `.xlsx` reports every number as changed.
- A sheet rename is detected heuristically (at least half the cells identical).
- Row/column insertions are *reported* but cells are still compared by address, so one inserted row can produce many "changed" cells.
- The Excel and Google Sheets add-ins are prototypes (see above).

## Limits and safety

**Reading files is bounded** (web, CLI and MCP all use the same limits). Override with environment variables:

| Limit | Default | Variable |
|---|---|---|
| File size (CLI/MCP; web uploads are capped separately, see below) | 200 MB | `YORAITO_MAX_FILE_MB` |
| Unpacked size of an `.xlsx` | 1 GB | `YORAITO_MAX_UNCOMPRESSED_MB` |
| Compression ratio of any single entry over 50 MB (zip-bomb guard) | 200:1 | `YORAITO_MAX_ZIP_RATIO` |
| Cells per workbook | 5,000,000 | `YORAITO_MAX_CELLS` |
| Time to read a workbook | 120 s | `YORAITO_PARSE_TIMEOUT_S` |
| Web upload size | 50 MB | `YORAITO_MAX_UPLOAD_MB` |

Zip and sheet-dimension checks run *before* the workbook is loaded. The time limit is cooperative (checked while
cells are read); a single enormous `load_workbook` step cannot be interrupted, which is why the pre-flight checks exist.
XML-bomb workbooks (entity expansion) are refused: `defusedxml` is a required dependency.

**Errors are safe by design.** Users see short, actionable messages (for example "The workbook has more than
5,000,000 cells…") with a stable `code` in the web API. Unexpected failures show only `Internal error (ref ab12cd)`;
the full traceback goes to the local log (stderr, or the file in `YORAITO_LOG_FILE`; level via `YORAITO_LOG_LEVEL`).
Use `--debug` on the CLI for tracebacks. The log records event codes and counts, not cell contents.

**Web app.** Binds to `127.0.0.1`, accepts only `localhost` host names, rejects cross-site requests, serves no
`/docs`/`/openapi.json`, and always deletes uploaded temp copies. It has no login, so run it only on a machine you trust.

## Development

```bash
# Reproducible setup (uses the committed uv.lock, same as CI)
uv sync --locked --all-extras
uv run pytest

# or with pip
pip install -e ".[all,dev]"
pytest

# Run specific test file
pytest tests/test_diff.py -v

# Dependency licence check (also runs in CI): permissive dependencies only
python scripts/check_licenses.py
```

CI (`.github/workflows/ci.yml`) runs on Linux, macOS and Windows with Python 3.11, 3.12 and 3.13: it checks that `uv.lock`
is current, installs strictly from the lockfile, runs the licence check, and runs the full test suite including the MCP tests.
The MCP server needs `mcp>=2.0`.

## License

GNU Affero General Public License v3.0 only (AGPL-3.0-only). See [LICENSE](LICENSE) for details.

## Contributing

Contributions welcome! Please open an issue or PR on GitHub.

---

Built by [Yoraito](https://github.com/YoraitoAI) — open-source finance tools for accountants and PE finance teams.
