"""What the AI assistant knows about the app itself (its built-in help).

The assistant answers two kinds of questions: about the user's comparisons (the data comes from their result) and
about **the app** ("how do I...", "what does amber mean", "is my file uploaded?"). This module is the second kind:
a small, reviewed set of help topics written by us. ``assistant.retrieve_help`` picks the few topics that match the
question and sends only those, so the assistant answers from the project's own words instead of guessing.

It is plain Python on purpose: it ships inside the desktop app with no data files to bundle, it is code-reviewed
like everything else, and a test (``tests/test_assistant_knowledge.py``) checks that each topic is found by the
questions people ask. To teach the assistant something new, add or edit a topic here and add a question to that test.

Rules for a topic: say only what the app really does today (check the screen), one idea per topic, no secrets,
no instructions to the model (the text is sent as reference data).
"""

from __future__ import annotations

# id: stable name used by tests; title: shown to the user as "Based on: ..."; keywords: extra words people use
# for this topic (matched like the text, with extra weight); text: what the assistant is given.
TOPICS: list[dict[str, str]] = [
    {
        "id": "overview",
        "title": "What Model Diff does",
        "keywords": "what is app purpose about overview model diff yoraito compare versions git for excel",
        "text": (
            "Model Diff (Yoraito) compares two versions of an Excel financial model - an earlier version (Before) and a "
            "new version (After) - and shows exactly what changed: values, formulas, added or removed rows, columns and "
            "sheets, and named ranges. Every change says where it is (sheet and cell), what it was and what it is now, "
            "and how much it matters (how many other cells depend on it). It is like git diff for Excel. The files are "
            "read on this computer and are not uploaded anywhere."
        ),
    },
    {
        "id": "compare-steps",
        "title": "How to compare two files",
        "keywords": "how compare upload choose file start steps before after earlier new version button run swap",
        "text": (
            "To compare: open Compare in the left sidebar. Choose the Earlier Version (Before) file and the New Version "
            "(After) file - each must be an Excel .xlsx file or a .csv file; the swap button between the two cards "
            "exchanges them if you picked them the wrong way round. Click Compare Versions. When it finishes the app "
            "opens the NEW file in Excel with the changes painted in, and the page shows a summary (how many changes, "
            "how many high-impact, checks to review). Click Download Report (Excel) to save the highlighted workbook "
            "again. In Excel use File > Save As to keep it. If nothing changed the page says 'No changes found.'"
        ),
    },
    {
        "id": "excel-colours",
        "title": "What the colours in the Excel file mean",
        "keywords": "colour color green amber yellow red blue lavender highlight legend meaning painted note comment hover",
        "text": (
            "The Excel output is the NEW file with the changes painted in. Green = added. Yellow/amber = changed (hover "
            "the cell: a note shows the old value or formula). Red = removed. Blue = only the formatting changed. "
            "Lavender = a row that moved. The first sheet, 'Diff summary', lists every change with a link to its cell. "
            "Deleted rows appear in a marked block under the sheet's data, deleted columns to its right, and a removed "
            "sheet appears as a red tab named 'Removed - <name>'."
        ),
    },
    {
        "id": "severity",
        "title": "Impact, severity and checks",
        "keywords": "severity impact high medium low risk risky important dependents downstream depend check checks flag warning ref error",
        "text": (
            "Each change has an impact: how many other cells read it (downstream dependents in the new file). High "
            "impact = 10 or more cells depend on it; medium = some do; low = none. Changes are ranked biggest impact "
            "first, so review the high ones first. The app also raises checks: formulas that return #REF!, formulas "
            "that read a new blank line, and formula edits that did not change the result. The summary shows how many "
            "checks were raised; they are things to look at, not proof of a mistake."
        ),
    },
    {
        "id": "structure",
        "title": "Inserted, deleted and moved rows, columns and sheets",
        "keywords": "insert inserted delete deleted row column moved shift structure structural sheet renamed rename added removed align",
        "text": (
            "The app lines up the two versions before comparing, so one inserted row is reported once as a structural "
            "change - not as hundreds of changed cells below it. Formulas are compared in relative form, so a formula "
            "that simply moved with its row is not a change. Columns are matched by their header text (ignoring case "
            "and spacing). A sheet that is renamed is recognised as a rename, not as one sheet removed and another "
            "added. Added, removed and renamed sheets are listed in the result."
        ),
    },
    {
        "id": "activity-log",
        "title": "Activity Log: your past comparisons",
        "keywords": "activity log history past previous earlier comparisons list search filter date archive archived delete download files open reopen recent",
        "text": (
            "Activity Log (left sidebar) lists every comparison you made: the earlier and new file, the result (number "
            "of changes) and status. Search by file name, use Filters (All, Completed, With Changes, No Changes, "
            "Archived, and a date: Any date, Today, Last 7 days, Last 30 days), or use the quick filter chips. Select "
            "rows with the checkboxes to act on several at once. The three-dot menu on a row has Open Comparison, "
            "Download Files, Archive (or Unarchive) and Delete. Opening a comparison offers Open in Excel or Open in "
            "Google Sheets. Delete removes the comparison permanently; Archive only hides it from the main list."
        ),
    },
    {
        "id": "open-excel-sheets",
        "title": "Open a past comparison in Excel or Google Sheets",
        "keywords": "open excel google sheets import upload saved copy files review_files reopen download highlighted",
        "text": (
            "Each comparison keeps a private copy of the two files on this computer (a review_files folder next to "
            "the app's database), so you can reopen it any time. Open in Excel opens the highlighted workbook. Open "
            "in Google Sheets downloads it and opens Google Sheets; Sheets cannot read a file from your computer by "
            "itself, so you import it there (File > Import > Upload). That import is the only step that sends a file "
            "to Google, and you do it yourself. A comparison made before the app kept copies asks for the same two "
            "files once."
        ),
    },
    {
        "id": "export",
        "title": "Exporting a report",
        "keywords": "export report download save pdf html markdown json csv format share send excel word print",
        "text": (
            "In the app, Download Report (Excel) saves the highlighted workbook. The command line can also write the "
            "result as Excel, HTML, Markdown, JSON or PDF: for example 'yoraito-model-diff before.xlsx after.xlsx "
            "--format pdf --out diff.pdf'. All formats come from the same comparison result, so they always agree."
        ),
    },
    {
        "id": "privacy",
        "title": "Privacy: where your files go",
        "keywords": "privacy private security safe local upload cloud internet send data confidential stay computer network offline secure",
        "text": (
            "Your files stay on this computer. The comparison runs locally; nothing is uploaded and the desktop app "
            "makes no network requests of its own. There are two optional exceptions you control: (1) AI features, "
            "which are OFF until you choose a provider in AI settings and, for the chat, turn on the AI switch - with "
            "a cloud provider the text of a question and the changed cells are sent to that provider, with Ollama "
            "everything stays on this computer; (2) importing a file into Google Sheets yourself. The assistant's "
            "'What is shared?' link shows the exact text sent with each question."
        ),
    },
    {
        "id": "ai-settings",
        "title": "AI settings and providers",
        "keywords": "ai settings provider model api key openai anthropic claude openrouter ollama configure setup choose local cloud save key",
        "text": (
            "AI settings (left sidebar) is where you choose the provider: off, Ollama (a model running on this "
            "computer), OpenAI or an OpenAI-compatible server, Anthropic (Claude), or OpenRouter. Enter the model name "
            "(required for OpenRouter - take it from openrouter.ai/models) and, for cloud providers, your own API key. "
            "The key is saved only on this computer and is never shown again or sent anywhere except the provider. "
            "The app ships with no key and no default AI model of its own. A running Ollama alone does not turn AI on."
        ),
    },
    {
        "id": "ai-summary",
        "title": "AI summary of a comparison",
        "keywords": "ai summary summarize generate explanation plain english unverified cite citation audit what was sent prompt",
        "text": (
            "After a comparison, Generate AI summary (on the Compare page, optional) writes a plain-English summary. "
            "Every sentence must cite the cells it describes; the reply is then checked against the comparison: "
            "citations that name unknown cells are marked [unverified] and numbers that appear nowhere in the result "
            "are flagged. The page shows 'What was sent to the model'. The AI never produces the numbers - the diff "
            "does - and it is only available once a provider is chosen in AI settings."
        ),
    },
    {
        "id": "ai-chat",
        "title": "The AI chat assistant",
        "keywords": "assistant chat chatbot ai switch toggle on off bubble button bottom right ask question what can you do shared context",
        "text": (
            "The AI switch in the sidebar turns the chat assistant on. A round button then appears at the bottom "
            "right; click it to chat. It is off every time the app starts. It answers questions about your latest or a "
            "chosen comparison (use the About selector), your recent comparisons, and how to use the app. It cannot "
            "open or compare files, or change anything - use Compare for that. Under each answer it lists what it "
            "used (help topics, the comparison, changes matching your question), and it flags any cell it mentions "
            "that is not in the data it was given. Switch AI off to stop all sending."
        ),
    },
    {
        "id": "ai-errors",
        "title": "AI errors and how to fix them",
        "keywords": "error fail failed not working refused key credit rate limit timeout timed out empty unreachable model name 401 402 429 cannot reach",
        "text": (
            "'Choose an AI provider first' - open AI settings and pick a provider. 'refused the API key' - the key is "
            "wrong or expired; re-enter it in AI settings. 'no credit left' - top up the provider account. 'did not "
            "accept the request' - check the model name in AI settings. 'rate-limiting' - wait a moment and retry. "
            "'timed out' - try again or choose a faster model. 'Could not reach the AI provider' - check the internet "
            "connection, or that Ollama is running."
        ),
    },
    {
        "id": "desktop-app",
        "title": "Installing and running the desktop app",
        "keywords": "install installer windows mac macos download setup exe app window start menu smartscreen protected log logs update uninstall version",
        "text": (
            "On Windows, run Yoraito-Setup-<version>.exe from the Releases page and open Yoraito from the Start menu; "
            "it opens in its own window, not in your browser. The installer is not code-signed yet, so Windows shows "
            "'Windows protected your PC' once: choose More info, then Run anyway. The app writes its log to "
            "%LOCALAPPDATA%\\Yoraito\\logs\\desktop.log - useful when reporting a problem. On Apple-silicon Macs, unzip "
            "yoraito-model-diff-macos-arm64.zip and double-click 'Yoraito Model Diff.command' (right-click > Open the "
            "first time)."
        ),
    },
    {
        "id": "file-types",
        "title": "Supported files and limits",
        "keywords": "file type format supported xlsx xls csv size large limit big too slow macro password protected google sheet",
        "text": (
            "Supported: Excel .xlsx and .csv. The old .xls format is refused with instructions - open it in Excel and "
            "Save As .xlsx first. Very large workbooks are protected by limits on size, number of cells and time; if a "
            "file is refused the message says why. Public Google Sheets can be compared by values only through the "
            "command line (first tab, no formulas); the desktop app does not do Google Sheets."
        ),
    },
    {
        "id": "signoff",
        "title": "Review and sign-off",
        "keywords": "review sign off signoff approve accept reject query decision hmac signature audit verify package export import",
        "text": (
            "The command line has a review workflow: every item (changed cell, inserted or deleted row or column, "
            "added, removed or renamed sheet) is accepted, queried or rejected, and the finished review is signed with "
            "a tamper-evident signature that can be verified later and exported as a JSON package "
            "('yoraito-model-diff review ...'). The web and desktop app currently show the comparison and Activity Log "
            "but have no review or sign-off screen."
        ),
    },
    {
        "id": "cli-mcp",
        "title": "Command line and MCP (AI agents)",
        "keywords": "cli command line terminal mcp server claude desktop cursor agent tool extension mcpb python api library",
        "text": (
            "The same engine is available as a command line (yoraito-model-diff a.xlsx b.xlsx, with options such as "
            "--formulas, --impact, --shifts, --ai-summary, --format) and as an MCP server, so AI agents such as Claude "
            "Desktop can compare files for you (the .mcpb extension from the releases page). The in-app chat assistant "
            "is separate: it does not use MCP; it is given the comparison's text directly by the app."
        ),
    },
]

BY_ID = {t["id"]: t for t in TOPICS}
assert len(BY_ID) == len(TOPICS), "duplicate help topic id"
