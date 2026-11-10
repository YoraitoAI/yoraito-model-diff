# Market Research & Marketing Strategy: yoraito-model-diff

## Part 1: Market Research

### The Problem

Financial professionals (accountants, PE/VC analysts, FP&A teams) regularly update Excel financial models. When a model changes, they need to know **exactly what changed** — values, formulas, structure — to review, approve, and audit. Today, this is done manually: scrolling through tabs, highlighting cells, copy-pasting into comparison sheets. This takes hours and is error-prone.

### Who Offers This Today (Competitive Landscape)

#### Direct Competitors

| Tool | Type | Price | Local? | Formula Diff | AI | Version Control | Shift Detection |
|------|------|-------|--------|-------------|-----|-----------------|-----------------|
| **Microsoft Spreadsheet Compare** | Desktop app (Office Pro Plus) | Free (with Office) | ✅ Yes | ❌ No | ❌ No | ❌ No | ❌ No |
| **Diffchecker** (diffchecker.com) | Web app | Free (limited) / $9/mo | ❌ No (upload) | ❌ No | ❌ No | ❌ No | ❌ No |
| **Beyond Compare** (Scooter Software) | Desktop app | $60 one-time | ✅ Yes | ❌ Basic | ❌ No | ❌ No | ❌ No |
| **xltrail** (xltrail.com) | Cloud SaaS | $15-50/user/mo | ❌ No (cloud) | ✅ Yes | ❌ No | ✅ Yes (git) | ❌ No |
| **Macabacus** | Excel add-in | $20-50/user/mo | ✅ Yes | ❌ Partial | ❌ No | ❌ No | ❌ No |
| **Floqast / BlackLine** | Enterprise SaaS | $$$$ (enterprise) | ❌ No (cloud) | ❌ Partial | ❌ No | ✅ Yes | ❌ No |
| **Excel "Compare and Merge"** | Built-in Excel | N/A | ✅ Yes | N/A | N/A | N/A | N/A |

#### Indirect Competitors / Alternatives

| Approach | Who Uses It | Limitations |
|----------|------------|-------------|
| **Manual comparison** (side-by-side Excel) | Everyone | Hours of work, error-prone, no audit trail |
| **VLOOKUP/XLOOKUP hacks** | Excel power users | Only compares values, not formulas or structure |
| **Copy-paste into comparison sheet** | Analysts | Manual, breaks with shifted rows/columns |
| **Git + text export** | Developers | Requires exporting to CSV/text, loses formatting and formulas |
| **Screen recording / screenshots** | Non-technical users | Not searchable, no diff |

#### Key Competitor Analysis

**1. Microsoft Spreadsheet Compare**
- **What it does**: Compares two workbooks cell-by-cell, shows differences in a grid
- **What works**: Free (with Office Pro Plus), local, no data sharing
- **What doesn't work**: Not integrated into Excel (separate app), clunky UI, no formula analysis, no impact analysis, no AI, no version control, no shift detection. Microsoft has not updated it in years. Not available in all Office editions.
- **Our advantage**: Integrated experience, formula analysis, impact analysis, AI summaries, version control, shift detection, modern UI

**2. Diffchecker (diffchecker.com)**
- **What it does**: Web-based text/file comparison including Excel files
- **What works**: Free tier, easy to use, no install
- **What doesn't work**: Requires uploading files to their servers (data sharing concern), basic cell comparison only, no formula analysis, no AI, no version control, no shift detection, limited free tier
- **Our advantage**: 100% local (no upload), formula analysis, AI summaries, version control, shift detection

**3. Beyond Compare (Scooter Software)**
- **What it does**: File comparison tool supporting Excel, text, images, etc.
- **What works**: Excellent for developers, handles large files, local
- **What doesn't work**: $60 one-time cost, not purpose-built for financial models, no formula analysis, no AI, no version control, no shift detection, steep learning curve
- **Our advantage**: Free, purpose-built for financial models, formula analysis, AI, version control, shift detection

**4. xltrail**
- **What it does**: Git for Excel — version control, diff, merge
- **What works**: Purpose-built for Excel, git integration, diff view
- **What doesn't work**: Cloud-based (data sharing concern), $15-50/user/month, requires cloud account, no AI summaries, no shift detection, no impact analysis
- **Our advantage**: Free, 100% local, AI summaries, shift detection, impact analysis, no per-user fees

**5. Macabacus**
- **What it does**: Excel add-in for financial modeling (formatting, linking, some comparison)
- **What works**: Integrated into Excel, popular with PE/IB analysts
- **What doesn't work**: $20-50/user/month, comparison is secondary feature, no AI, no version control, no shift detection
- **Our advantage**: Free, comparison is primary feature, AI summaries, version control, shift detection

**6. Floqast / BlackLine**
- **What it does**: Enterprise close management with reconciliation and comparison
- **What works**: Enterprise-grade, audit trails, compliance
- **What doesn't work**: Very expensive (enterprise pricing), cloud-based, overkill for simple model diffing, no AI summaries
- **Our advantage**: Free, lightweight, purpose-built for model diffing, AI summaries, no enterprise commitment

### Market Gaps (What Nobody Does Well)

1. **No free, local-first, purpose-built Excel diff tool** — Microsoft's tool is buried and outdated, Diffchecker requires upload, Beyond Compare costs $60
2. **No formula-level diff with impact analysis** — nobody shows "which downstream cells are affected by this change"
3. **No AI-powered change explanations** — nobody uses LLMs to explain what changed in plain English
4. **No version control for Excel** (git-like save/diff/rollback/branch) — xltrail does git but requires cloud
5. **No shifted reference detection** — nobody detects row/column insertions properly (LCS-based)
6. **No Google Sheets comparison** — Google Sheets has NO native comparison feature at all
7. **No Excel/Sheets add-in for comparison** — no native "Compare" button like Word/PowerPoint have

### Why This Gap Exists

- **Microsoft** has Spreadsheet Compare but hasn't invested in it (it's a legacy tool from Office Pro Plus)
- **Google** has Compare for Docs and Slides but never built it for Sheets
- **Commercial tools** (xltrail, Macabacus) focus on enterprise features, not simple diffing
- **Web tools** (Diffchecker) require uploading files (data sharing concern)
- **Open source** has no dedicated Excel diff tool — developers use git on CSV exports (loses formulas)

### Our Opportunity

yoraito-model-diff fills a gap that **every major player has ignored**:
- Microsoft ignores Excel comparison (has it for Word/PowerPoint but not Excel)
- Google ignores Sheets comparison (has it for Docs/Slides but not Sheets)
- Commercial tools are expensive and cloud-based
- Open source has nothing purpose-built

**We are the only tool that is: free + local + purpose-built + AI-powered + formula-aware + version-controlled.**

---

## Part 2: Marketing Strategy

# Marketing Strategy: yoraito-model-diff

## Target Audience

1. **PE / VC Finance Teams** (highest value) — model comparison during due diligence, IC prep
2. **Accounting Firms / Auditors** (highest volume) — reviewing client models, audit trails
3. **FP&A Teams** (enterprise) — monthly model updates, scenario comparison
4. **Excel Power Users** (early adopters) — manual comparison pain

## Positioning

**Primary message**: "See exactly what changed between two Excel models — in seconds, not hours."

**Supporting messages**:
- "Every number has a receipt" (audit trail)
- "AI explains what changed in plain English" (accessibility)
- "100% local — your data never leaves your computer" (security)
- "Free and open source" (no per-user fees)

**Anti-positioning**: "We're not an Excel editor. We're not an accounting tool. We're the diff tool that Excel should have built."

## Go-To-Market Channels

### Phase 1: Community Seeding (Weeks 1-4)
- Post on r/excel, r/FPandA, r/accounting with demo video
- Share on LinkedIn with before/after comparison GIF
- Post on Hacker News (Show HN)
- Reach out to Excel influencers for reviews
- Target: 500 GitHub stars, 50 active users

### Phase 2: Professional Communities (Weeks 4-8)
- Guest posts on FP&A and accounting blogs
- Present at CPA/CFA chapter meetings
- YouTube tutorial series: "How to diff financial models"
- Partner with accounting software communities
- Target: 2,000 GitHub stars, 200 active users

### Phase 3: Enterprise Outreach (Weeks 8-16)
- Direct outreach to PE firms and accounting firms
- Free onboarding + training
- Case studies
- Target: 5 enterprise pilots, 5,000 GitHub stars

## Key Marketing Assets Needed

1. **Demo video** (2 min) — two models compared, diff highlighted, AI summary, export
2. **Before/After GIF** — manual comparison (painful) vs. yoraito-model-diff (instant)
3. **Landing page** — yoraito.ai/model-diff with download button, demo video
4. **Case study template** — "How [Firm] saved 10 hours/week on model reviews"
5. **Comparison table** — vs. manual, vs. Spreadsheet Compare, vs. paid tools

## Distribution

### One-Click Installer (Priority 1)
- Windows: PyInstaller → `yoraito-model-diff.exe` (double-click, opens browser)
- macOS: PyInstaller → `.app` bundle or `.dmg`
- Distribution: GitHub Releases page
- No pip, no terminal, no Python needed

### Excel Add-in (Priority 2)
- Phase 1: Sideload via "Insert > My Add-ins > Upload My Add-in"
- Phase 2: Publish to Microsoft AppSource
- Add-in is a thin launcher → opens local web app

### Google Sheets Add-on (Priority 3)
- Phase 1: Copy-paste Apps Script code
- Phase 2: Publish to Google Workspace Marketplace

### Desktop App (Priority 4 — Ideal End State)
- Tauri or Electron wrapping web app + Python backend
- Single `.exe`/`.dmg` download
- No browser, no terminal, no localhost confusion

## Metrics to Track

- GitHub stars (target: 500 in first month)
- Downloads (target: 1,000 in first month)
- Active users (target: 50 in first month)
- Demo video views (target: 10,000 in first month)
- Enterprise inquiries (target: 5 in first quarter)

## AI Strategy

Users bring their own AI:
- OpenAI (GPT-4o, etc.)
- Anthropic (Claude)
- Ollama (local models: Llama, Mistral, etc.)
- Any OpenAI-compatible endpoint (LM Studio, vLLM, etc.)
- Microsoft Copilot (via OpenAI-compatible API)

Configuration via environment variables:
- YORAITO_AI_PROVIDER: openai | anthropic | ollama | auto
- YORAITO_AI_API_KEY: API key
- YORAITO_AI_BASE_URL: Base URL (for local/cloud endpoints)
- YORAITO_AI_MODEL: Model name

No AI lock-in. No data sent to third parties. AI runs on user's configured endpoint.
