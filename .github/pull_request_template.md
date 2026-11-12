## What and why

## How it was tested
- [ ] `pytest -q` passes; new behaviour or the bug fix has a test
- [ ] Result shape changed: `python scripts/export_schema.py` run and committed
- [ ] UI changed: `npm run build` run and `dist/` committed
- [ ] Alignment or parser changed: `python scripts/benchmark.py` still passes
- [ ] No real client data in `testing/`

## Risks / notes for the reviewer
