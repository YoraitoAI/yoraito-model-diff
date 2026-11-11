# Phase 1 — Release hygiene: plan

Status: **IMPLEMENTED.** Approved with the recommended option for all five decisions (stacked on the fix branch; cooperative deadline + pre-flight; MCP credentials removed too; `certifi` allow-listed; default limits kept).
Branch: `phase-1/release-hygiene` (stacked on `fix/security-installer-impact-ai-config`).

### Outcome and deviations from this plan
- **Tests:** 197 pass (was 133) in an environment built strictly from `uv.lock`, on Python 3.11, 3.12 and 3.13 (Windows). Linux/macOS CI legs have not run yet.
- **Found while implementing (not in the plan):**
  - The deadline used `time.monotonic()`, which has ~15 ms resolution on Windows before Python 3.13, so tiny deadlines never tripped on 3.11/3.12. Switched to `time.perf_counter()` (found only because the older Pythons were run locally).
  - openpyxl re-wraps defusedxml's `EntitiesForbidden` in a plain `ValueError`; the parser walks the exception chain to report "XML constructs that are not allowed".
  - The MCP SDK hides every exception except `ToolError` as "Error executing tool …", so tools raise `ToolError` with the safe message.
  - A licence-check bug (GPLv3 / LGPLv3 classed as OK because of the trailing version suffix) was caught by unit cases and fixed; those cases are now `tests/test_license_check.py`.
- **Dropped after your library list arrived:** `pytest-cov` (not on the allow-list) was removed from the dev dependencies and the lock; coverage is still measured ad hoc.
- **Not done:** CI badge in the README (the repository owner in the README and in the git remote differ); first real CI run on GitHub.


## Goal
A clean install is safe, reproducible and tested on all three OSes, and the web/CLI/MCP surfaces cannot be pushed over by hostile files or leak internals.

## What I verified first (clean virtualenv, `pip install -e ".[dev]"`, Python 3.13)
| Check | Result |
|---|---|
| Full suite incl. `test_mcp.py` with real `mcp` | **140 passed** (the 7 MCP tests run; nothing to "fix" in the import) |
| `from mcp.server.mcpserver import MCPServer` | **Correct for `mcp` 2.x** (2.3.0 installed). It does **not** exist in 1.x, but `pyproject.toml` says `mcp>=1.0` → real bug is the version bound |
| `defusedxml` on a clean install | **Absent**; `openpyxl.xml.DEFUSEDXML == False` → no XML-bomb protection today |
| Licence audit of all 49 installed packages | No GPL/AGPL/unknown. One weak-copyleft: `certifi` (MPL-2.0). Others MIT/BSD/Apache/PSF/MIT-CMU (`pillow`) |
| `uv` | Not installed on this machine |

## Work items
**1.1 Dependencies and lockfile** (`pyproject.toml`, `uv.lock`)
- Add `defusedxml>=0.7.1` (PSF licence) to base dependencies; set `mcp>=2.0`; de-duplicate the `dev` extra vs `[dependency-groups]`; set `asyncio_default_fixture_loop_scope = "function"` (silences the pytest-asyncio warning).
- Generate a universal `uv.lock` (uv installed only into the throwaway venv, not your global Python). pip users are unaffected (extras stay).
- Add `scripts/check_licenses.py` (fails on GPL/AGPL/SSPL/unknown; small allow-list with a comment per exception) and run it in CI.

**1.2 CI** (`.github/workflows/ci.yml`)
- Matrix: `ubuntu`, `macos`, `windows` × Python `3.11`, `3.12`, `3.13`. Steps: checkout → set up uv → `uv sync --locked --all-extras` → `uv lock --check` → licence check → `pytest`.
- Read-only token (`permissions: contents: read`); actions pinned to commit SHAs (looked up at implementation time).
- I can only run the 3.13/Windows leg locally; the other 8 legs run for the first time on GitHub.

**1.3 Web hardening** (`web/app.py`)
- `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` → `/docs`, `/redoc`, `/openapi.json` return 404.
- Remove the `credentials_path` form field. Authenticated Google Sheets reads its service-account path **only from the server environment** (`YORAITO_GOOGLE_CREDENTIALS`), never from a request.
- No more `str(e)` to clients (see 1.4).

**1.4 Safe errors** (new `errors.py`, `logging`)
- Typed errors with user-safe messages and a stable `code`: `UnsupportedFile`, `FileTooLarge`, `ParseLimitExceeded`, `CorruptWorkbook`, `ParseTimeout`.
- Web returns `{"detail": <safe message>, "code": ...}`; any other exception → HTTP 500 `"Internal error (ref ab12cd)"` with the full traceback written to the local log only. CLI prints the safe message (`--debug` shows the traceback); MCP returns the safe message.
- Add Python `logging` (stderr; optional file via `YORAITO_LOG_FILE`) — no cell contents or file paths at INFO level.

**1.5 Parse limits** (new `limits.py`, used by `parse_file` so web, CLI and MCP share them)
| Limit | Default | Env override |
|---|---|---|
| File size on disk (CLI/MCP; web keeps its 50 MB upload cap) | 200 MB | `YORAITO_MAX_FILE_MB` |
| Total uncompressed size of the `.xlsx` zip | 1 GB | `YORAITO_MAX_UNCOMPRESSED_MB` |
| Compression ratio of any single zip entry over 50 MB | 200:1 | `YORAITO_MAX_ZIP_RATIO` |
| Cells per workbook (pre-flight from each sheet's declared `<dimension>`, then enforced again while reading) | 5,000,000 | `YORAITO_MAX_CELLS` |
| Parse wall-clock time | 120 s | `YORAITO_PARSE_TIMEOUT_S` |
- `defusedxml` rejection (entity expansion/bombs) is mapped to `CorruptWorkbook`.
- Zip and dimension checks run **before** `load_workbook`, so a bomb is refused without being loaded.

## Decisions I need from you
1. **Branch stacking.** The fix PR is not merged yet. *Recommend:* Phase 1 PR targets `fix/security-installer-impact-ai-config`, retargeted to `main` once that merges (keeps PRs small and in order). Alternative: wait for the merge.
2. **Time limit mechanism.** (A) Run parsing in a child process and kill it on timeout — hard guarantee, but ~0.5 s extra start-up on Windows and results must be copied back. (B) Cooperative deadline checked inside the row loop, bounded by the zip/dimension pre-flight — cheap, but cannot interrupt a single huge `load_workbook` call. *Recommend B now:* Phase 3 moves to read-only streaming, where a cooperative deadline is effective; the pre-flight bounds the worst case. I'll switch to A if you want the hard guarantee today.
3. **MCP credentials.** `modeldiff_compare_sheets` also takes a `credentials_path` from the caller. *Recommend* removing it too and using the same `YORAITO_GOOGLE_CREDENTIALS` variable, for the same reason as the web field.
4. **`certifi` (MPL-2.0).** Weak, file-level copyleft; fine as an unmodified dependency, and it only arrives via `httpx`/`openai`/`anthropic`. *Recommend* allow-listing it explicitly in `check_licenses.py`. Say so if "MIT-compatible only" should mean stricter.
5. **Default limits above** (200 MB / 1 GB / 200:1 / 5 M cells / 120 s). They're guesses sized so that a 20 MB model (the figure on your start screen) is comfortably inside; tell me your real largest model if you have one.

Commits will use the repo's existing author identity, as for the first PR, unless you say otherwise.

## Tests added (all must fail before / pass after)
- `/docs`, `/redoc`, `/openapi.json` → 404; a request with `credentials_path` never reaches the Sheets loader.
- Corrupt workbook, unsupported type and an injected unexpected error → response bodies contain **no** temp path, exception text or traceback; unexpected error returns a `ref` and logs the traceback.
- Fixtures: a zip bomb (high ratio), a "billion laughs" XML workbook, a workbook whose declared dimension exceeds the cell limit, an over-limit file, and a forced deadline overrun — each rejected via **web, CLI and MCP** with the same error code.
- `openpyxl.xml.DEFUSEDXML is True` in the test environment; `uv lock --check` and the licence check run in CI.

## Done when
- `pytest` passes on the local leg (target ≥ 150 tests, MCP included) **and** all 9 CI legs are green on the PR.
- A fresh `uv sync --locked` environment reproduces the same package versions.
- `PROJECT_CONTEXT.md` (§2, §8, §11, §12, §13, §14) and `README` updated: limits table, env vars, security notes, CI badge, measured test count.

## Not in Phase 1
Moving `mcp` to an optional extra (it makes the base install ~15 packages heavier — worth deciding later), dropping the unused `.xls` upload whitelist entry, any schema/engine change (Phases 2–5), UI changes (Phase 7).

## Risks / unknowns
- CI results for macOS/Linux and Python 3.11/3.12 can't be seen until GitHub runs them; I'll need you to share the first run's outcome (no `gh` CLI here).
- Declared `<dimension>` values can be wrong or missing; that's why the limit is enforced again while reading.
- A clean resolve today pulls newer versions than my earlier machine (e.g. `duckdb` 2.0, `fastapi` 0.16x); the suite passes on them, and the lockfile freezes them.
