# Manual test — web review workflow

A browser script for the Phase 7 UI (start → review → sign-off). Everything runs locally; no data leaves the machine. Uses the sample workbooks in `testing/` (`model_v1.xlsx` / `model_v2.xlsx`) or any two versions of a real model.

## Setup

```bash
pip install -e ".[all]"
yoraito-model-diff web          # http://localhost:17842
```

Delete `reviews.db` in the working directory first for a clean slate (the review store holds the decisions).

## 1. Start a review

| # | Step | Expected |
|---|---|---|
| 1.1 | Open `http://localhost:17842` | Sidebar (model-diff, New review), "Runs on this computer" note |
| 1.2 | Click the BEFORE card, pick `testing/model_v1.xlsx` | File name shown on the card |
| 1.3 | Click the AFTER card, pick `testing/model_v2.xlsx` | File name shown on the card |
| 1.4 | Click **Compare versions** | Navigates to the review screen (review id `r…` appears later in Recent reviews) |

## 2. Review the changes

| # | Step | Expected |
|---|---|---|
| 2.1 | Read the header | `model_v1.xlsx → model_v2.xlsx`, both sha256 prefixes, "Reviewed 0 of 4" (or the real count) |
| 2.2 | Check the stat cards | Changes found = summary total; Checks raised = `summary.checks_failed` with the first check message; Status = open |
| 2.3 | Look at the ranked list | Groups ranked high-first; each row shows labels, badges (value changed / formula logic / row added) and "Open" |
| 2.4 | Click the first group | Right panel: BEFORE → AFTER values, what it affects (impact cells), decision buttons |
| 2.5 | Click **Accept** | Status pill flips to "Accepted"; "Reviewed 1 of N"; Current decision line shows the choice |
| 2.6 | Select another group, type a comment, click **Query modeller** | Decision "Queried" with the comment stored |
| 2.7 | Decide the rest | "Go to sign-off" becomes enabled |

## 3. Sign off

| # | Step | Expected |
|---|---|---|
| 3.1 | Click **Go to sign-off** | Sign-off screen: decisions table (change, cell, decision, comment) |
| 3.2 | Type a reviewer name, click **Sign and export** | "Signed off by …" with a signature prefix |
| 3.3 | Click **Verify signature** | Alert: "Signature verified: the report and decisions match." |
| 3.4 | Download **Review package (JSON)** | A JSON file with `kind: yoraito-review-package`, decisions and the signature |
| 3.5 | In a terminal: `yoraito-model-diff review verify <review-id>` | "PASS: the report and decisions match the signature." |
| 3.6 | Try deciding again in the UI | The review is frozen: the decision buttons are replaced by the signed-off note |

## 4. Tamper check (optional, thorough)

| # | Step | Expected |
|---|---|---|
| 4.1 | Edit `reviews.db` in any way (e.g. open with DuckDB and change a decision) | — |
| 4.2 | `yoraito-model-diff review verify <review-id>` | **FAIL** — the review does not match its signature |

## 5. Carry a review to another store (optional)

```bash
yoraito-model-diff review export <review-id> review.json
YORAITO_REVIEW_DB=other.db yoraito-model-diff review import review.json
YORAITO_REVIEW_DB=other.db yoraito-model-diff review verify <review-id>   # PASS
```

## 6. AI state (optional)

The review screen's AI note reflects `/api/llm-status`: with no `YORAITO_AI_*` set it says AI is off (even if a local Ollama is installed — it names the installed models). With `YORAITO_AI_PROVIDER=ollama` set server-side, the note says AI is enabled; summaries always stay CLI/library-side in this UI.

## Known gaps (by design, see docs/PROGRESS.md)

- PDF/HTML export from the sign-off screen is not offered (needs the original files re-uploaded; use the CLI).
- Version-history sidebar is deferred (web reviews are keyed by file hashes, not paths).

## 5. Realistic multi-sheet data (header mapper, sheet-level items, complete sign-off)

Generate (or use the committed copy in `testing/realistic/`):

```bash
pip install faker                       # development only
python scripts/make_realistic_models.py # writes testing/realistic/acme_model_v1.xlsx, _v2.xlsx, EXPECTED_CHANGES.md
```

Compare `acme_model_v1.xlsx` (BEFORE) with `acme_model_v2.xlsx` (AFTER) and check the screen against `testing/realistic/EXPECTED_CHANGES.md`.

| # | Step | Expected |
|---|---|---|
| 5.1 | Compare the pair | 20 items; `Changes found 24` = 14 cells + 8 row/column changes + 2 sheet changes |
| 5.2 | Read the "Columns matched by header row" line | Summary 3→5, Revenue 4→5, Costs 3→3, Assumptions 1→1, Staff 1→1 |
| 5.3 | Find `Column D inserted` on Revenue | Owner column; the 3 edited customers are reported in column F, not as shifted data |
| 5.4 | Find `Sheet 'Scenarios' added` | Shows its 12 cells (A1: Scenario ...), not only its name |
| 5.5 | Find `Sheet 'Headcount' renamed to 'Staff'` | Rename, not "removed + added"; Staff shows the deleted row 6, the new row 27 and two salary edits |
| 5.6 | Find `Row 39` on Revenue (formula logic) | Shows the SUM formulas old → new (the range now includes the 2 new customers) |
| 5.7 | Accept only the changed cells | `Reviewed 10 of 20 items`; **Go to sign-off is disabled** |
| 5.8 | Accept the remaining items | `20 of 20`; the button enables |
| 5.9 | Sign and export, then Verify signature | "Signature verified: the report and decisions match." |

Note: the generated files have no saved values (Python wrote them), so the status card warns about it.

