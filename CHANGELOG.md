# Changelog

All notable changes. This project is a pre-1.0 preview; the result schema is versioned separately
(`schema_version`, currently 1.0) and only gains optional fields within a version.

## Unreleased (0.1.0 preview)

### Added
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
AI hardening. See `PROJECT_CONTEXT.md`.
