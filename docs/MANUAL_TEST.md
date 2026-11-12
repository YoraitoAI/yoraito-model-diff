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
