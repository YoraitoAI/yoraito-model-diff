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

### modeldiff.compare
Diff two models. Returns JSON with summary and all changes.

```
modeldiff.compare(file_a="model_v1.xlsx", file_b="model_v2.xlsx")
```

### modeldiff.summary
Get human-readable summary. Set ai=true for AI-powered explanation.

```
modeldiff.summary(file_a="model_v1.xlsx", file_b="model_v2.xlsx", ai=true)
```

### modeldiff.impact
Get downstream impact of a changed cell.

```
modeldiff.impact(file_a="v1.xlsx", file_b="v2.xlsx", sheet="Revenue", cell="B12")
```

### modeldiff.export
Export diff report to file.

```
modeldiff.export(file_a="v1.xlsx", file_b="v2.xlsx", format="markdown", output_path="diff.md")
```

### modeldiff.version
Save a model version for tracking.

```
modeldiff.version(file_path="model.xlsx", message="Q3 update", author="analyst")
```

### modeldiff.rollback
Rollback to a previous version.

```
modeldiff.rollback(file_path="model.xlsx", version_id="v20261110-abc123")
```

## Workflow

1. **Compare**: Start with `modeldiff.compare` to see what changed
2. **Summarize**: Use `modeldiff.summary` with `ai=true` for plain-English explanation
3. **Impact**: For important changes, use `modeldiff.impact` to see downstream effects
4. **Export**: Use `modeldiff.export` to generate a report for stakeholders
5. **Version**: Use `modeldiff.version` to save a snapshot before making changes
6. **Rollback**: Use `modeldiff.rollback` if changes need to be reverted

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
