# Demo Video Script: yoraito-model-diff

**Duration**: about 90 seconds
**Format**: Screen recording with voiceover
**Target**: Accountants, PE finance teams, Excel power users
**Before recording**: use the Windows program from the latest release, and a pair of files where the new version
has a few changed cells, an inserted row, and a changed formula (for example the pair in `testing/`, or
`python scripts/make_realistic_models.py`). Use only the screens and buttons that exist in the app; nothing here
should be shown that the program does not do.

---

## Scene 1: The Problem (0:00 - 0:15)

**Visual**: Someone flicking between two Excel windows, scrolling through tabs, highlighting cells by hand.

**Voiceover**: "You've updated your financial model. Now you need to know what changed. Comparing two workbooks by
hand takes hours, and you're never sure you caught everything."

**Text overlay**: "Manual model comparison: hours of work, easy to miss changes"

---

## Scene 2: Start the Program (0:15 - 0:30)

**Visual**: Downloads page on GitHub, the single `.exe`. Double-click it. The black window appears, then the
browser opens on "Compare two versions".

**Voiceover**: "Download one file and double-click it. Nothing to install. It runs on your own computer, and your
files are never uploaded."

**Text overlay**: "One file · double-click · runs on your computer"

---

## Scene 3: Compare (0:30 - 0:50)

**Visual**: Click the BEFORE card and choose the approved file. Click the AFTER card and choose the new file.
Click **Compare Versions**. The status line reads "N changes found. Opened in Excel."

**Voiceover**: "Choose the version you approved, then the new version, and click Compare. A few seconds later
Excel opens with the new file."

**Text overlay**: "Choose two files → Compare"

---

## Scene 4: The Result in Excel (0:50 - 1:15)

**Visual**: The opened workbook. Pan over a sheet: green cells (added, including an inserted row), yellow cells
(changed). Hover a yellow cell so its note shows the old value. Switch to the first sheet, **Diff summary**, and
click a link to jump to a changed cell. Point at the red list for deleted rows.

**Voiceover**: "Green is new, yellow is changed, and the note on the cell shows what it was before. The first
sheet lists every change with a link to the cell. Anything that no longer exists, like a deleted row, is listed
there in red."

**Text overlay**: "Green added · Yellow changed (note shows the old value) · Red removed"

---

## Scene 5: Keep It, or Come Back Later (1:15 - 1:30)

**Visual**: In Excel choose File, Save As. Back in the app, click **Activity Log** in the sidebar, click **Open** on a
row, and show the two buttons **Open in Excel** and **Open in Google Sheets**. Show the three dots (Archive, Delete,
Download files).

**Voiceover**: "Save it from Excel like any other file. Every comparison is kept in the list, and one click opens
it again, in Excel or in Google Sheets."

**Text overlay**: "Save from Excel · Activity Log · Open in Excel or Google Sheets"

Note for the editor: do not claim Google Sheets opens by itself. If shown, show the import step (File, Import,
Upload), because Google cannot read a file from the computer on its own.

---

## Scene 6: Call to Action (1:30 - 1:40)

**Visual**: GitHub page. Star button. Download button.

**Voiceover**: "Free and open source. MIT license. Try it today."

**Text overlay**: "github.com/YoraitoAI/yoraito-model-diff · Free · Open Source · Runs on your computer"

---

## Production Notes

- **Resolution**: 1080p (1920x1080)
- **Screen recording**: Use OBS or ScreenStudio
- **Voiceover**: Record separately, sync in post
- **Music**: Light, upbeat background track (low volume)
- **Captions**: Add subtitles for accessibility
- **Thumbnail**: Split screen. Left: two Excel windows side by side. Right: the coloured result.
- **Upload to**: YouTube, LinkedIn, Twitter/X, Reddit (r/excel)

## Companion Assets

1. **Screenshot**: the coloured workbook next to its Diff summary sheet.
2. **Short GIF** (10 seconds): Compare, then Excel opening with the colours.
3. **Social post**: "I built git diff for Excel. Pick two versions, get the new one coloured in. Free and open source. [link]"
