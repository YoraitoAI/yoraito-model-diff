# Branding

Yoraito Labs brand assets for **model diff**, from the Yoraito Labs lockups pack (v2). Only this product's lockups are
kept here; the pack also holds the other Yoraito products.

| File | Use it on |
|---|---|
| `model-diff-lockup-light.*` | paper (`#FAF8F3`) background, ink text, ink ring |
| `model-diff-lockup-dark.*` | ink (`#10192E`) background, paper text, gold ring |
| `model-diff-lockup-ink-transparent.*` | any light surface (no background) |
| `model-diff-lockup-paper-transparent.*` | any dark surface (no background) |

The wordmark text is outlined, so the SVGs need no font. The app embeds the same mark and wordmark as React
components (`webui/src/views/Brand.tsx`); if the lockups change, regenerate that file from the SVGs.

## Design language used in the app

| Token | Value | Where |
|---|---|---|
| Ink navy | `#10192E` | sidebar, primary buttons, text on paper |
| Paper | `#FAF8F3` | page background, text on ink |
| Gold | `#D9A441` | the one accent: ring of the mark, active-tab edge, switches, focus rings |
| Display type | Iowan Old Style / Palatino / Georgia (heavy) | page titles, dialog titles, summary numbers. System fonts only: the desktop app makes no network requests, so no web fonts are loaded. |
| Body type | Segoe UI / system sans | tables, forms, everything else |

Rules of thumb: gold is for marks, edges and focus, never for small text on paper (it is too light to read).
Added / changed / removed colours (green / amber / red) are meaning, not brand, and stay as they are, in the app and
in the Excel output. The app icon (`desktop/assets/icon.*`) is drawn by `desktop/make_icon.py` from the same mark.
