# yoraito-model-diff

**Git for Excel.** Diff two Excel/CSV financial models and see what changed — values, formulas, structure, named ranges — in a readable format. Every change has a source, a timestamp, and an explanation.

Like `git diff` but for `.xlsx`. Every number has a receipt.

## Features

- **Cell-level diff** — Compare every cell across two models
- **Formula analysis** — Detect formula changes, dependency impact
- **Shifted reference detection** — LCS-based 2D diff detects row/column insertions
- **Named range tracking** — Added, removed, and changed named ranges
- **Impact analysis** — Downstream dependents of changed cells
- **AI summaries** — LLM explains changes in plain English (optional)
- **Version history** — Save, diff, rollback, and branch models (DuckDB)
- **Multiple export formats** — Console, HTML, Markdown, JSON, PDF
- **MCP server** — Expose all operations as MCP tools for AI agents
- **Google Sheets support** — Diff Google Sheets (public or authenticated)
- **Local-first** — Models stay on your machine. No cloud upload.

## Quick Start

### Install

```bash
pip install yoraito-model-diff
```

Or from source:

```bash
git clone https://github.com/YoraitoAI/yoraito-model-diff.git
cd yoraito-model-diff
pip install -e .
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

### Excel Add-in

1. Start the local server: `yoraito-model-diff-web`
2. Sideload the add-in from `addins/excel/manifest.xml`
3. Click "Compare Models" in the Excel ribbon
4. Select a second file → diff runs locally

### Google Sheets Add-in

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
| `modeldiff.compare` | Diff two models, returns JSON summary |
| `modeldiff.summary` | Human-readable summary with optional AI |
| `modeldiff.impact` | Downstream impact of a changed cell |
| `modeldiff.export` | Export report (markdown/html/json/pdf) |
| `modeldiff.version` | Save model version |
| `modeldiff.rollback` | Rollback to previous version |
| `modeldiff.compare_sheets` | Diff two Google Sheets |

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

## Architecture

- **Parser**: openpyxl for Excel, csv module for CSV, gspread for Google Sheets
- **Diff engine**: Cell-level comparison with formula, value, and format tracking
- **Shift detection**: LCS-based 2D diff for row/column insertions
- **Version storage**: DuckDB + Parquet (no Postgres, no SQLite)
- **MCP server**: Python (mcp library), stdio transport
- **AI**: Optional, works with any OpenAI-compatible endpoint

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
