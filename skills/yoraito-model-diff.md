---
name: yoraito-model-diff
description: Diff two Excel/CSV financial models and show what changed (formulas, values, structure). Use when comparing financial models, reviewing model changes, or tracking version history.
---

# yoraito-model-diff Skill

## When to Use

- User wants to compare two Excel/CSV financial models
- User asks "what changed" between two model versions
- User needs to review formula changes in a financial model
- User wants to track model version history
- User needs to rollback to a previous model version

## Available MCP Tools

### modeldiff_compare
Diff two models. Returns JSON with summary and all changes.

```
modeldiff_compare(file_a="model_v1.xlsx", file_b="model_v2.xlsx")
```

### modeldiff_summary
Get human-readable summary. Set ai=true for AI-powered explanation.

```
modeldiff_summary(file_a="model_v1.xlsx", file_b="model_v2.xlsx", ai=true)
```

### modeldiff_impact
Get downstream impact of a changed cell.

```
modeldiff_impact(file_a="v1.xlsx", file_b="v2.xlsx", sheet="Revenue", cell="B12")
```

### modeldiff_export
Export diff report to file.

```
modeldiff_export(file_a="v1.xlsx", file_b="v2.xlsx", format="markdown", output_path="diff.md")
```

### modeldiff_version
Save a model version for tracking.

```
modeldiff_version(file_path="model.xlsx", message="Q3 update", author="analyst")
```

### modeldiff_rollback
Rollback to a previous version.

```
modeldiff_rollback(file_path="model.xlsx", version_id="v20261110-abc123")
```

## Workflow

1. **Compare**: Start with `modeldiff_compare` to see what changed
2. **Summarize**: Use `modeldiff_summary` with `ai=true` for plain-English explanation
3. **Impact**: For important changes, use `modeldiff_impact` to see downstream effects
4. **Export**: Use `modeldiff_export` to generate a report for stakeholders
5. **Version**: Use `modeldiff_version` to save a snapshot before making changes
6. **Rollback**: Use `modeldiff_rollback` if changes need to be reverted

Name cells by their labels, not only their address. Each change and moved value carries `row_label` and
`col_label` (the row's text, such as "Revenue", and the column heading, such as "Q2" or "FY2027"); an impact
result carries `labels` for the cell and every dependent. Say "Revenue, Q2 (P&L!C2)", and do not guess what a
column means when it has no label.

## CLI Usage

```bash
# Console diff
yoraito-model-diff a.xlsx b.xlsx

# HTML report
yoraito-model-diff a.xlsx b.xlsx --format html --out diff.html

# Save version
yoraito-model-diff save model.xlsx -m "Q3 update"

# View history
yoraito-model-diff history model.xlsx

# Diff two versions
yoraito-model-diff vdiff model.xlsx v1_id v2_id

# Rollback
yoraito-model-diff rollback model.xlsx v1_id

# MCP server (stdio)
yoraito-model-diff-mcp
```

## AI Boundary

- AI summarizes diffs. Code calculates diffs. No AI-generated numbers.
- Every number in output comes from code, not LLM.
- Human approval required for writes (version save, rollback).
