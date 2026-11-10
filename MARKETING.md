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
