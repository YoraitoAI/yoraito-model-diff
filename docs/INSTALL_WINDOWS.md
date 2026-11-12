# Using yoraito-model-diff on Windows (no Python, no command line)

yoraito-model-diff compares two versions of an Excel model and shows you what changed, so you can review it,
accept or reject each change, and sign off. It runs **on your own computer**. Your files are not uploaded.

## Get it

1. Open the project's **Releases** page on GitHub:
   `https://github.com/YoraitoAI/yoraito-model-diff/releases`
2. Under the latest release, download **`yoraito-model-diff-windows-x64.exe`**.

That single file is the whole program. There is nothing to install.

## Start it

1. Double-click `yoraito-model-diff-windows-x64.exe`.
2. Windows may show a blue screen, **"Windows protected your PC"**. This is because the program is new and
   not yet code-signed. Click **More info**, then **Run anyway**.
3. A black window opens and, a few seconds later, your web browser opens on the app. **Keep the black window
   open** while you work. It is the program running.

## Use it

1. **BEFORE** is the version you approved. Click it and choose that Excel file.
2. **AFTER** is the new version. Click it and choose that file.
3. Click **Compare versions**.
4. Go through the list. For each item choose **Accept**, **Query modeller** or **Reject**, and add a comment if
   you like. Items include changed cells, inserted or deleted rows and columns, and added or renamed sheets.
5. When every item is decided, click **Go to sign-off**, then **Sign and export**. **Verify signature** checks
   the record has not been altered, and **Review package (JSON)** saves it as a file.

## When you are done

Close the black window. That stops the program.

## Where your reviews are kept

In your own user folder: `%LOCALAPPDATA%\yoraito-model-diff\reviews.db` (paste that into the File Explorer
address bar). It contains your comparison results and decisions, so treat it as confidential. To remove
everything, delete the `.exe` and that folder.

## If something goes wrong

| What you see | What to do |
|---|---|
| The browser did not open | Type the address shown in the black window (usually `http://localhost:17842`) into your browser. |
| The black window says it is already running | It is. The program opened your browser on the running copy. |
| The usual address is busy | The program picks the next free one and shows it in the black window. |
| Your antivirus blocks or deletes the file | New, unsigned programs are sometimes flagged by mistake. Check the file (below) and ask your IT team to allow it. |
| The program closes with an error message | Take a screenshot of the message and [open an issue](https://github.com/YoraitoAI/yoraito-model-diff/issues). |

**Check your download.** Each release also has a `.sha256` file. In PowerShell, run
`Get-FileHash .\yoraito-model-diff-windows-x64.exe -Algorithm SHA256` and compare the result with the text in
that file. They should match.

## What this download does not include

- It reads **`.xlsx` and `.csv`** files. Older `.xls` files: open them in Excel and Save As `.xlsx` first.
- AI summaries and private Google Sheets are not in this download (they need extra components). AI is off by
  default in any case, and comparing two files never needs it.
- It compares two saved files. It does not watch a live sheet and does not edit your workbook.
