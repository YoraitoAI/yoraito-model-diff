# Changelog

All notable changes. This project is a pre-1.0 preview; the result schema is versioned separately
(`schema_version`, currently 1.0) and only gains optional fields within a version.

## Unreleased (0.1.0 preview)

### Added
- **Accept all remaining** on the review screen: one click (with a confirmation) decides every item that has no
  decision yet. Items already marked Query or Reject are never changed, and each bulk-accepted item carries the
  comment "Accepted in bulk" in the signed record. API: `POST /api/review/{id}/decide-remaining`.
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
