# yoraito-model-diff

**Git for Excel.** Diff two Excel/CSV financial models and see what changed — values, formulas, structure, named ranges — in a readable format. Every change has a source, a timestamp, and an explanation.

Like `git diff` but for `.xlsx`. Every number has a receipt.

## Features

- **Cell-level diff** — Compare every cell across two models
- **Formula analysis** — Detect formula changes, dependency impact
- **Shifted reference detection** — LCS-based detection reports likely row/column insertions (informational; cells are still compared by address)
- **Named range tracking** — Added, removed, and changed named ranges
- **Impact analysis** — Downstream dependents of changed cells
- **AI summaries** — LLM explains changes in plain English (optional)
- **Version history** — Save, diff, rollback, and branch models (DuckDB, one history per file). Rollback updates the history only; it does not rewrite your file
- **Multiple export formats** — Console, HTML, Markdown, JSON, PDF
- **MCP server** — Expose all operations as MCP tools for AI agents
- **Google Sheets support** — Diff Google Sheets by values (public sheets: first tab only; no formulas)
- **Local-first** — Models stay on your machine. No cloud upload. (If you configure a cloud LLM for AI summaries, the changed cell values in the summary prompt are sent to that provider.)

## Quick Start

### Install

```bash
pip install yoraito-model-diff
```

Or from source:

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

# Detect shifted references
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
```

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

### Google Sheets

```bash
# Diff two public Google Sheets
yoraito-model-diff --sheets <url_a> <url_b>
```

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

## MCP Tools

| Tool | Description |
|------|-------------|
| `modeldiff_compare` | Diff two models, returns JSON summary |
| `modeldiff_summary` | Human-readable summary with optional AI |
| `modeldiff_impact` | Downstream impact of a changed cell |
| `modeldiff_export` | Export report (markdown/html/json/pdf) |
| `modeldiff_version` | Save model version |
| `modeldiff_rollback` | Rollback to previous version |
| `modeldiff_compare_sheets` | Diff two Google Sheets |

## AI Integration

yoraito-model-diff supports AI summaries via any OpenAI-compatible endpoint:

```bash
# Set environment variables
export YORAITO_AI_API_KEY=sk-...
export YORAITO_AI_BASE_URL=https://api.openai.com/v1  # or any compatible endpoint
export YORAITO_AI_MODEL=gpt-4o  # or any model

# Use AI summary
yoraito-model-diff a.xlsx b.xlsx --ai-summary
```

Supports local models (Ollama, MLX, vLLM, llama.cpp) and cloud providers (OpenAI, Anthropic, Google, OpenRouter).

- Only the `YORAITO_AI_*` variables are read. `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` are deliberately ignored, so a key in your shell can never silently send model data to a cloud provider.
- With nothing configured, a locally running Ollama is detected and **its first installed model is used** (set `YORAITO_AI_MODEL` to choose another).
- `YORAITO_AI_TIMEOUT` (seconds, default 120) controls how long to wait; slow local models may need more.
- With no AI available you get a plain count summary instead.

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

## Security notes (web app)

The web app binds to `127.0.0.1`, accepts only `localhost` host names, and rejects cross-site requests. It has no login, so run it only on a machine you trust. Uploads are capped (default 50 MB, `YORAITO_MAX_UPLOAD_MB`) and their temp copies are always deleted.

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run specific test file
pytest tests/test_diff.py -v
```

## License

MIT License. See [LICENSE](LICENSE) for details.

## Contributing

Contributions welcome! Please open an issue or PR on GitHub.

---

Built by [Yoraito](https://github.com/YoraitoAI) — open-source finance tools for accountants and PE finance teams.
