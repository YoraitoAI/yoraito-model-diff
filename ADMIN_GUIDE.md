# Admin Guide: yoraito-sync Setup

## 1. YORAITO_CORE_TOKEN Secret ✅ DONE

**Status**: Set on 2026-11-11
**Value**: Used the existing `gh` CLI token (has `repo` scope, can read yoraito-core)
**Location**: yoraito-sync repo → Settings → Secrets and variables → Actions

**Note**: This uses a personal access token. For production, consider creating a dedicated fine-grained PAT:
1. Go to GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens
2. Create token with "Read access to code and metadata" for YoraitoAI/yoraito-core
3. Update the secret with the new token value

## 2. Code Signing Certificate ⚠️ NEEDS PURCHASE

**What**: Windows code signing certificate to avoid SmartScreen warnings
**Cost**: $200-400/year (DigiCert, Sectigo, or similar)
**Process**:
1. Purchase an EV (Extended Validation) code signing certificate from a CA
   - DigiCert: https://www.digicert.com/signing/code-signing-certificates
   - Sectigo: https://sectigo.com/ssl-certificates-tls/code-signing
   - SSL.com: https://www.ssl.com/certificates/code-signing/
2. Complete identity verification (organization validation)
3. Download the certificate (usually a .pfx file)
4. Store the certificate securely (GitHub Secrets or local keychain)

**For the GitHub workflow** (in #20), add these secrets:
- `CODESIGN_CERT`: Base64-encoded .pfx certificate
- `CODESIGN_PASSWORD`: Certificate password

**Inno Setup integration** (add to the .iss file):
```iss
[Setup]
SignTool=signtool sign /f "cert.pfx" /p "password" /tr http://timestamp.digicert.com /td sha256 /fd sha256 $f
```

**GitHub Actions step** (add to the workflow):
```yaml
- name: Sign executables
  run: |
    echo "${{ secrets.CODESIGN_CERT }}" | base64 -d > cert.pfx
    signtool sign /f cert.pfx /p "${{ secrets.CODESIGN_PASSWORD }}" /tr http://timestamp.digicert.com /td sha256 /fd sha256 dist/*.exe
```

## 3. NetSuite HTTPS Relay Page ⚠️ NEEDS HOSTING

**What**: An HTTPS page that receives NetSuite's OAuth redirect and forwards the code to the local Yoraito app.

**Created**: `relay/netsuite-relay.html` (in the yoraito-model-diff repo)

**Hosting options** (pick one):
1. **GitHub Pages** (free, easiest):
   - Create a new repo: `YoraitoAI/netsuite-relay`
   - Enable GitHub Pages (Settings → Pages → Source: main branch)
   - Upload `netsuite-relay.html` as `index.html`
   - URL: `https://yoraitoai.github.io/netsuite-relay/` ✅ LIVE

2. **Vercel** (free, auto-deploy):
   - `vercel deploy relay/`
   - URL: `https://netsuite-relay.vercel.app`

3. **Cloudflare Pages** (free):
   - Upload `relay/` directory
   - URL: `https://netsuite-relay.pages.dev`

**NetSuite app configuration**:
- Callback URL: `https://yoraitoai.github.io/netsuite-relay/?code=...&state=...` ✅ LIVE
- The relay page forwards the code to `http://127.0.0.1:17842/api/netsuite/callback`
- The relay page will forward the code to `http://127.0.0.1:17842/api/netsuite/callback`

## 4. Live Account Testing ⚠️ NEEDS CREDENTIALS

### TallyPrime
- **Requirement**: TallyPrime installed with a company open, port 9000 accessible
- **Test**: Run `yoraito-sync` with Tally connector, verify master data, ledger, trial balance
- **Checklist**:
  - [ ] TallyPrime running with company open
  - [ ] Port 9000 accessible (firewall)
  - [ ] Master data (groups, ledgers, parties, stock items) pulled
  - [ ] Day Book vouchers pulled month by month
  - [ ] Trial balance matches Tally's own
  - [ ] AR/AP aging from party balances

### NetSuite
- **Requirement**: NetSuite account with SuiteQL access, OAuth 2.0 app configured
- **Test**: Run `yoraito-sync` with NetSuite connector
- **Checklist**:
  - [ ] OAuth 2.0 app created in NetSuite
  - [ ] HTTPS relay page hosted and configured
  - [ ] Master data (accounts, vendors, customers, items) pulled
  - [ ] TransactionAccountingLine ledger pulled (primary book)
  - [ ] Trial balance, P&L, balance sheet computed
  - [ ] AR/AP aging from open invoices/bills
  - [ ] Change tracking (lastmodifieddate + per-month totals)
  - [ ] OneWorld subsidiaries as separate tenants

### Sage Accounting
- **Requirement**: Sage developer app (client ID + secret), Sage account with data
- **Test**: Run `yoraito-sync` with Sage connector
- **Checklist**:
  - [ ] Sage developer app created
  - [ ] Client secret stored in keychain
  - [ ] Business selected (X-Business header)
  - [ ] Master data (accounts, contacts, tax rates) pulled
  - [ ] Ledger from ledger entries + transactions
  - [ ] Trial balance computed and tied out against Sage's
  - [ ] AR/AP aging from open invoices
  - [ ] Change tracking (updated_or_created_since)

### QuickBooks Online (already working)
- **Checklist**:
  - [ ] Hosted login works
  - [ ] Bring-your-own login works
  - [ ] Full sync (master data, GL, P&L, BS, CF, aging, trial balance)
  - [ ] Change data capture works
  - [ ] Windows exe reads stored timestamps (needs tzdata)

### Xero (already working, reconnect fixed in #19)
- **Checklist**:
  - [ ] PKCE login works
  - [ ] Reconnect adds only ticked orgs (#19)
  - [ ] Master data, budgets, P&L, BS, trial balance, aging
  - [ ] Ledger from Journals (Advanced tier)

### Zoho Books (already working)
- **Checklist**:
  - [ ] Login at correct data centre
  - [ ] Master data, ledger, trial balance, P&L, BS
  - [ ] AR/AP aging from open invoices/bills

## Summary

| Item | Status | Action Required |
|------|--------|-----------------|
| YORAITO_CORE_TOKEN secret | ✅ Done | None (set with gh token) |
| Code signing certificate | ⚠️ Needs purchase | Buy EV cert ($200-400/yr) |
| NetSuite HTTPS relay | ⚠️ Needs hosting | Deploy relay/netsuite-relay.html |
| Live account testing | ⚠️ Needs credentials | Set up test accounts |
