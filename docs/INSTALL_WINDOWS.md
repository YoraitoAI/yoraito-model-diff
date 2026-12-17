# Using yoraito-model-diff on Windows (no Python, no command line)

yoraito-model-diff compares two versions of an Excel model and opens the new version in Excel with every change
coloured in, like a git diff. It runs **on your own computer**. Your files are not uploaded.

## Get it

1. Open the project's **Releases** page on GitHub:
   `https://github.com/YoraitoAI/yoraito-model-diff/releases`
2. Under the latest release, download **`Yoraito-Setup-<version>.exe`** (for example `Yoraito-Setup-0.1.0-alpha.3.exe`).

## Install and start it

1. Double-click the downloaded file. Windows may show a blue screen, **"Windows protected your PC"**. This is
   because the app is new and not yet code-signed. Click **More info**, then **Run anyway**.
2. Follow the wizard (no administrator rights needed). Leave **Run Yoraito** ticked on the last page.
3. Yoraito opens **in its own window**. It does not use your web browser. Next time, open **Yoraito** from the
   Start menu or the desktop shortcut.

## Use it

1. **BEFORE** is the version you approved. Click it and choose that Excel file.
2. **AFTER** is the new version. Click it and choose that file.
3. Click **Compare Versions**. A few seconds later Excel opens your **AFTER** file with the changes coloured in.
4. Read the colours (the first sheet, **Diff summary**, lists every change with links to the cells):

   | Colour | Meaning |
   |---|---|
   | Green | Added: new cells, inserted rows or columns, new sheets |
   | Yellow | Changed: a note on the cell shows the old value or formula |
   | Red | Removed: the cell is blank now; a note shows what it held |
   | Blue | Only the formatting changed |
   | Lavender | A row that moved |

   Rows, columns and sheets that no longer exist cannot be put back where they were (that would shift every
   formula). They are drawn in red instead: deleted rows in a marked block under the sheet's data (with their old
   row number), deleted columns to its right, and a removed sheet as a red **Removed - name** tab. They are also
   listed in red on the **Diff summary** sheet.
5. To keep the coloured file, use **File, Save As** in Excel. It is a copy: your two original files are never changed.

Under the button, **Comparison Preview** lists the five most important differences with their sheet name, location
and type (Added, Modified or Deleted), and **Change Summary** counts what was added, modified and deleted. **Full
Report** opens the coloured file in Excel again, **Download Report (Excel)** saves it, **Clear** empties one file box,
and **New Comparison** empties both and starts again.

**Earlier comparisons.** The **Activity Log** tab (left side; the sidebar can be collapsed with the arrows) keeps every
comparison you made, with its result (for example "7 Changes" or "No Changes"). Search by file name, use the quick
filters (All, Completed, With Changes, No Changes, Archived) or **Filters**, and sort by date. **Open** gives a small
panel with **Open in Excel** or **Open in Google Sheets**; the three dots at the end of a row offer **Open
Comparison**, **Download Files** (a zip of the two originals and the coloured workbook), **Archive** and **Delete**
(this removes the saved copies of the two files too). Tick rows to archive or delete several at once. For Google
Sheets, the program downloads the file
and opens a blank sheet; there choose **File, Import, Upload**, pick the downloaded file and **Replace
spreadsheet**. That upload is the only step that sends anything to Google. A comparison made before this version
asks you once for the two original files.

## When you are done

Close the Yoraito window. That stops the app.

## Where your reviews are kept

In your own user folder: `%LOCALAPPDATA%\Yoraito` (paste that into the File Explorer address bar, or use
**File, Open data folder** inside the app). It holds `reviews.db` (your comparison results), `review_files\` (a
private copy of each pair of files, so a past comparison can be reopened in Excel) and `logs\`. Treat the folder as
confidential. Uninstalling does not delete it; to remove everything, uninstall Yoraito and delete that folder.
History and AI settings from the earlier one-file program (`%LOCALAPPDATA%\yoraito-model-diff`) are copied in the first time.

## If something goes wrong

| What you see | What to do |
|---|---|
| Yoraito opens in my browser at `localhost` | You are running the old one-file program (`yoraito-model-diff-windows-x64.exe`). Download `Yoraito-Setup-<version>.exe` from the Releases page instead and install it. |
| Nothing happens when I start it | Yoraito runs one copy at a time. Look for it in the taskbar, or wait a few seconds: the first start takes longer. |
| It says the engine stopped or did not start | Choose **Restart Yoraito**. If it keeps happening, open **File, Open log folder**, and send `desktop.log` and `backend-output.log` in an [issue](https://github.com/YoraitoAI/yoraito-model-diff/issues). |
| Your antivirus blocks or deletes the file | New, unsigned programs are sometimes flagged by mistake. Check the file (below) and ask your IT team to allow it. |
| Excel did not open after Compare | The screen shows where the coloured file was saved: open it from there. A program that opens `.xlsx` files (Excel) must be installed. |

**Check your download.** Each release also has a `.sha256` file. In PowerShell, run
`Get-FileHash .\Yoraito-Setup-<version>.exe -Algorithm SHA256` and compare the result with the text in
that file. They should match.

## What this download does not include

- It reads **`.xlsx` and `.csv`** files. Older `.xls` files: open them in Excel and Save As `.xlsx` first.
- AI summaries are optional and off until you open **AI settings** in the app and choose a provider (local
  Ollama or a cloud provider with an API key). Comparing two files never needs it; when you do generate a summary,
  the changed cell text in the prompt is sent to the provider you chose. The **AI assistant** switch in the
  sidebar (off every time the app opens) adds a chat button that answers questions about your comparisons using the
  same provider; "What is shared?" in the chat shows exactly what each question sends. Private (authenticated) Google Sheets
  need extra components and are not included; public Google Sheets work in the app.
- It compares two saved files. It does not watch a live sheet and does not edit your workbook.
- The coloured Excel is a rebuilt copy of the **AFTER** file: charts, pictures, pivot tables and macros are not
  kept in it, and formula results are recalculated when Excel opens it. Your original files keep everything.
- The review, sign-off and signed-report workflow is no longer in the web screens. It is still available from
  the command line (`yoraito-model-diff review ...`) for developers.
