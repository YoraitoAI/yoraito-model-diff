# Changelog

All notable changes. This project is a pre-1.0 preview; the result schema is versioned separately
(`schema_version`, currently 1.0) and only gains optional fields within a version.

## Unreleased (0.1.0 preview)

### Added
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

### Fixed
- The review screen crashed (blank page, React error #31) for any comparison with an inserted row or column.
- A blank row inserted or deleted next to a content row produced a duplicate event.
- Non-ASCII labels were erased by label normalisation.
- `scripts/benchmark.py` had been a syntax error since Phase 4.

## Earlier
Phases 1-8: release hygiene (lockfile, CI, safe errors, parse limits), one versioned result schema, saved values,
row/column alignment, classify/group/rank/check, review workflow with signed reports, React review UI,
AI hardening. See `PROJECT_CONTEXT.md`.
