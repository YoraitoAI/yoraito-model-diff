# Contributing

Thanks for helping. This tool compares two versions of a financial model, so the bar is **correctness first**:
a wrong "no change" or a wrong "changed" erodes the only thing a reviewer relies on.

## Set up

```bash
git clone https://github.com/YoraitoAI/yoraito-model-diff.git
cd yoraito-model-diff
pip install -e ".[dev]"
pytest -q                       # about 1-2 minutes
```

Python 3.11+. The web UI source is in `webui/` (React + TypeScript + Vite); a built copy is committed under
`src/yoraito_model_diff/web/static/dist/`.

```bash
cd webui && npm install && npm run build   # type-checks, then rebuilds the committed copy
```

If you change the UI, commit the rebuilt `dist/` files together with the source.

## Before you open a pull request

- `pytest -q` passes. New behaviour has a test, and a bug fix has a test that failed before the fix.
- Changed the result shape (`schema.py`)? Run `python scripts/export_schema.py` and commit
  `docs/result.schema.json` (a test fails if it is stale). Add optional fields only; do not change or remove
  existing ones within `schema_version` 1.0.
- Touched the alignment engine or the parser? Run `python scripts/benchmark.py` (20,000 x 20 cells must still
  give exactly the 10 edits and 1 inserted row it expects).
- Changed what a reviewer sees? Walk through `docs/MANUAL_TEST.md`.
- Keep dependencies MIT-compatible. CI checks the lockfile and the licences (`uv lock --check` and
  `scripts/check_licenses.py`); add a dependency only if it is needed.

## Test data

Do not commit real client models. Use `scripts/make_realistic_models.py` (needs `pip install faker`, development
only) to generate a seeded multi-sheet pair with an answer key (`testing/realistic/EXPECTED_CHANGES.md`).
Files under `testing/` must be synthetic.

## Where things live

`docs/ARCHITECTURE.md` explains the flow and the modules; `PROJECT_CONTEXT.md` is the detailed snapshot.

## Reporting bugs

Open an issue with the two files if you can share them (anonymised), what you expected, and what the tool
reported. For security problems, do **not** open a public issue: see `SECURITY.md`.
