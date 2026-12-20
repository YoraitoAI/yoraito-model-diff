# Changelog

All notable changes. This project is a pre-1.0 preview; the result schema is versioned separately
(`schema_version`, currently 1.0) and only gains optional fields within a version.

## 0.1.0-alpha.5 (2026-12-20)

### Added
- **AI assistant grounded in the app and the question:** local keyword retrieval picks the app help topics and the changes of the selected comparison that match the question, on top of the comparison digest; the answer lists what it used ("Based on …") and flags any cell it names that is not in the data it was given.
- **Saved chats:** one conversation per comparison in the local review database, with a searchable picker, "Load earlier", clear chat, and deletion with its comparison. Answers render as Markdown tables, lists and bold text (as plain text nodes, never HTML).
- **Optional hosted AI proxy:** `proxy/worker.js` (Cloudflare Worker) keeps an OpenRouter key server-side, fixes one model and enforces daily per-install, per-IP and global caps; the included **Yoraito AI** provider is offered only when `YORAITO_AI_PROXY_URL` is configured (`docs/AI_HOSTED.md`).
- **Operator setup:** `YORAITO_AI_*` settings can come from a `.env` file in the app data folder (`YORAITO_ENV_FILE` overrides), and `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` in that file are recognised.

## 0.1.0-alpha.4 (2026-12-17)

### Changed
- **Brand refresh:** the web UI, desktop loading screen, HTML/PDF reports and app icon now use the Yoraito Labs lockups v2: ink navy `#10192E`, warm paper `#FAF8F3` and gold `#D9A441` as the accent, with the ring-and-check mark and outlined “model diff” wordmark. Headlines use a heavy soft serif stack (system fonts only; the app makes no network requests). Status colours stay unchanged. The browser tab is now titled “Model Diff” and carries an inline brand favicon, and the AI assistant switch’s focus ring is fixed. Product lockups and a short guide are in `branding/`.

## 0.1.0-alpha.3 (2026-12-17)

### Added
- **AI assistant chat:** an **AI assistant** switch in the sidebar (off at every start) shows a round button at the
  bottom right that opens a chat about the selected comparison and the recent comparisons: summarize the report,
  riskiest changes, which formulas changed, how to read the Excel output. It uses the existing AI settings (no second
  settings store), has a **What is shared?** view of the exact text each question sends, treats file text as data
  (prompt-injection hardening), and refuses to answer while the switch is off. Routes: `/api/assistant/{status,enabled,context,chat}`.
- **OpenRouter provider** in AI settings (and `YORAITO_AI_PROVIDER=openrouter`). The key is sent only to OpenRouter's own
  address, and there is deliberately no default model: you choose one, so the app ships no model name for it.

## 0.1.0-alpha.2 (2026-12-16)

### Changed
- **Windows desktop installer:** the Windows download is now the own-window desktop app installer
  (`Yoraito-Setup-0.1.0-alpha.2.exe`, with Start menu and desktop shortcuts) instead of the browser/local
  one-file program. Installing copies existing review history and AI settings from the earlier one-file
  data folder. The release workflow builds the installer and smoke-tests both the engine and the installed
  app before publishing.

## 0.1.0-alpha.1 (2026-12-16)

### Added
- **In-app AI settings:** the downloaded app has an **AI settings** panel in the sidebar to choose local Ollama,
  OpenAI/OpenAI-compatible or Anthropic (Claude), with an optional model, base URL and API key. Settings are stored
  only on this computer in `ai-settings.json` next to the reviews database; the API key is write-only and is never
  returned by the API or shown after saving. AI stays off until a provider is saved. The web UI gains an **AI summary**
  section on the comparison result (and shows the prompt that was sent). Providers use plain HTTP so the packaged app
  needs no extra SDK packages; `YORAITO_AI_*` environment variables still work for the CLI and MCP server.
- **Row and column labels:** every change and moved value carries `row_label` and `col_label`, the text that
  labels its row (the first text cell to its left) and its column (the header row, else the nearest text above;
  a date or year in the top row also counts). Impact results carry `labels` for the cell and its dependents.
  Console, Markdown and HTML reports show them: `P&L!E6 (Rent, Q4): 96000 -> 120000`. Without them an AI client
  read the quarter columns of a budget as years. Optional fields; schema 1.0 is unchanged otherwise.
- **Typed-over formula check:** a cell that held a formula in the old file and a typed value in the new one is a
  `formula_to_value` check (high): "1 formula was replaced by a typed value on sheet 'P&L' (first: E6, was
  =Assumptions!$B$5)". It counts in `checks_failed`, and the HTML report now lists the checks like the console and
  Markdown reports.
- **MCP folder compare:** `modeldiff_compare_folder` compares the two `.xlsx`/`.csv` files in a folder, older
  first, so a person can name one folder instead of two full paths.
- **Hosted MCP files:** with `YORAITO_MCP_HOSTED=1`, the MCP tools accept HTTPS URLs for `file_a`/`file_b`,
  download them to a temporary file (public hosts only, 200 MB cap), and delete them after the comparison.
  Local paths are restricted to `YORAITO_MCP_ROOTS`; export returns the report instead of writing a file.
- **MCP pack:** model-diff can be served by `yoraito-mcp` as the `modeldiff` pack, next to the other Yoraito tools,
  with the same seven `modeldiff_*` tools and its skill. The standalone `yoraito-model-diff-mcp` command is unchanged.
- **New look:** a dark, collapsible sidebar (Compare, Activity Log, and the "Local Processing" note) and redesigned
  pages, in a quiet frosted-glass style. Brand colour (Yoraito indigo `#4361ee` on deep navy `#1a1a2e`, as on the website)
  covers about a quarter of the screen (the sidebar, the main action, small accents); everything else is neutral, and
  the added / modified / deleted colours appear only as small icons and dots (non-brand colour on screen fell from
  about 2% to 0.1%). The Activity Log table scrolls sideways inside its card with the Actions column pinned at the right
  edge, and the row menu is drawn above the table so it is never clipped. The web UI stylesheet was rewritten; styles
  of the removed review screens are gone.
- **Activity Log tab** (own page): every comparison, with a file-name search, quick filters with counts (All,
  Completed, With Changes, No Changes, Archived), a Filters menu (with a date range), a Result column ("7 Changes",
  "No Changes"), date sorting, paging, row selection with bulk Archive / Delete, **Open**, and a three-dot menu:
  **Open Comparison**, **Download Files** (zip of the two originals and the highlighted workbook), **Archive** and
  **Delete** (removes the saved file copies too; a signed-off one needs a second confirmation). API:
  `POST /api/review/{id}/archive|unarchive|delete`, `GET /api/review/{id}/download`; the list now carries
  `archived` and `total_changes`. Both are kept in small separate tables, so existing databases are untouched.
- **Compare page:** **Comparison Preview** (top five items: sheet, location, details, type), **Change Summary**
  (Added / Modified / Deleted / Sheets Changed; the three counts add up to Total Changes), "completed in N seconds",
  **New Comparison**, **Download Report (Excel)**, **Full Report** (opens it in Excel), **Clear** on each file box
  (instead of Replace) and drag-and-drop of files.
- **Deleted content is now visible in red in the Excel file:** deleted rows in a marked block under the sheet's data
  (old row number alongside), deleted columns to its right, and a removed sheet as a red "Removed - name" tab.
  Nothing existing moves and no formula changes. Previously these were only listed on the Diff summary sheet.
- **Desktop app (Electron), in `desktop/`:** the web app in its own window, with an NSIS installer (per-user, no
  administrator rights) built by `desktop/build_desktop.py`. It runs the existing engine as a one-folder PyInstaller
  backend on `127.0.0.1`, keeps its data in `%LOCALAPPDATA%\Yoraito\` (copying earlier history from the one-file
  program's folder, never moving it), blocks every network request except its own backend, and switches off the AI and
  Google-by-URL routes. Guide: `docs/DESKTOP.md`. The web app and the comparison engine are unchanged.
- The landing page's **Download for Windows** button finds the newest release's `.exe` (pre-releases included)
  and links straight to it; if that lookup fails it opens the Releases page.
- **Simplified web app.** "Compare versions" opens the new file in Excel with the changes coloured in; the user
  saves it from Excel. The list of earlier comparisons shows a small panel on click with two choices, **Open in
  Excel** and **Open in Google Sheets** (downloads the file and opens Sheets to import it). The web review screen,
  the sign-off screen and the reviewer-name field are removed from the web app; the review, decision and sign-off
  workflow remains in the CLI (`review ...`), the API and the store.
- **Highlighted Excel** ("redline"): the new file with the differences painted in like a git diff. Green is
  added (new cells, inserted rows/columns, new sheets), amber is changed (a cell comment shows the old value or
  formula), red is removed (the cell is blank now; a comment shows what it held), blue is a format-only change,
  lavender is moved rows. The first sheet, "Diff summary", lists every change with links to the cells and, from a
  review that has decisions, the decision and comment. Rows/columns and sheets that no longer exist in the new file cannot
  be painted without shifting every formula, so they are listed there in red. CLI: `--format excel --out changes.xlsx`; API: `GET /api/review/{id}/redline` and
  `POST /api/review/{id}/redline/open`. A review keeps a private copy of its two files in `review_files/` next to
  its database (`YORAITO_REVIEW_FILES` to move it) to build this. Opened and checked in real Excel.
  A review made before the files were kept asks once for the two original files (checked against the review's
  SHA-256 fingerprints; a wrong file is refused): `POST /api/review/{id}/files`.
- **Accept all remaining** (store, API and CLI): decides every item that has no decision yet. Items already marked
  Query or Reject are never changed, and each bulk-accepted item carries the comment "Accepted in bulk" in the
  signed record. API: `POST /api/review/{id}/decide-remaining`. (The web review screen that had the button was
  later removed, see "Simplified web app" above.)
- One-file Windows program for non-developers: double-click, the browser opens, nothing to install.
  Built and smoke-tested by `.github/workflows/release.yml` and attached to a GitHub Release with a
  SHA-256 checksum; guide in `docs/INSTALL_WINDOWS.md`. The launcher keeps review records in the user's own
  data folder (not the folder it was started from), finds a free port if the usual one is busy, reuses a
  running copy, and shows errors instead of closing the window.
- Header-row detection per sheet and matching of columns by normalised header labels (case, spacing,
  punctuation, any script); the report gains a `headers` section.
- Sheet added / removed / renamed are review items, with a preview of an added or removed sheet's contents.
- `docs/ARCHITECTURE.md`; a seeded realistic multi-sheet test-data generator with an answer key.
- Community files: `CONTRIBUTING.md`, `SECURITY.md`, issue and pull request templates.

### Changed
- The Windows release check now also starts a comparison and downloads the highlighted Excel from the built
  program. The Windows guide, landing page and demo-video script describe the real flow (Compare, Excel opens);
  the landing page no longer offers a PyPI install (the package is not on PyPI) or presents AI summaries and
  Google Sheets diffing as headline features of the Windows download.
- Sign-off requires a decision on every item (changed cells, inserted/deleted/moved rows and columns, sheet
  changes), in the store as well as the UI. The review screen lists every item with its sheet and reconciles
  with "Changes found".
- Sheet rename detection also compares rows regardless of position, so a renamed sheet that also had rows
  inserted or deleted is still recognised as a rename.
- Start-screen options that were not wired are disabled and labelled.
- `reviews.db` (signed reviews about real models) is git-ignored.
- `install.bat` / `install.sh` install from the GitHub source archive (they pointed at PyPI, where there is no package).
- `build_installer.py` takes `--out` and uses absolute paths (it could not build from another folder).

### Fixed
- **Report wording:** text, Markdown and HTML reports printed every sheet present in both files as "Sheets
  unchanged", even sheets with changes. They now say "Sheets with changes" and "Sheets with no changes". The JSON
  field `sheets.unchanged` keeps its meaning (in both files under the same name).
- **Typed values:** a side with no formula shows "(typed value)" instead of `None`.
- **Float noise:** person-facing reports show 1400000.0 instead of 1400000.0000000002 (15 significant digits).
  JSON keeps the exact values.
- A sheet identical in both versions had every formula that points at another sheet reported as changed.
- A cell holding an empty string was reported as removed when the other file had no cell there.
- Formulas stored with a leading "=" inside the formula element were shown as `==B1+B2`.
- Large sheets were quadratic: 30,000 rows took 410 s, now 35 s.
- A re-sorted list was reported as N rows inserted plus N rows deleted; it is now N rows moved.
- Floating-point noise (for example 40 vs 40.00000000001) in a constant was reported as an edit.
- The review screen crashed (blank page, React error #31) for any comparison with an inserted row or column.
- A blank row inserted or deleted next to a content row produced a duplicate event.
- Non-ASCII labels were erased by label normalisation.
- `scripts/benchmark.py` had been a syntax error since Phase 4.

## Earlier
Phases 1-8: release hygiene (lockfile, CI, safe errors, parse limits), one versioned result schema, saved values,
row/column alignment, classify/group/rank/check, review workflow with signed reports, React review UI,
AI hardening.
