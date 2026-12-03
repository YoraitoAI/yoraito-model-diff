# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Use GitHub's private reporting: the repository's
**Security** tab, then **Report a vulnerability**. Include the file or request that triggers it and the version
(`yoraito-model-diff --version`). We aim to acknowledge reports within a few working days.

## Supported versions

This is a pre-1.0 preview (`0.1.x`). Only the latest `main` is supported.

## Threat model, in brief

yoraito-model-diff is **local-first**: it runs on your machine and does not upload files. The main risks it is
built to withstand:

- **Hostile workbooks** (XML bombs, zip bombs, enormous sheets): `defusedxml` is required, and uploads and
  parsing are bounded by size, cell-count and time limits (`limits.py`). Failures show a safe message; technical
  detail goes to the log.
- **The local web server** accepts only localhost host and origin headers, serves no API docs, and escapes
  content that comes from workbooks.
- **AI is off by default.** When you configure a provider, the changed values in the summary prompt are sent to
  it, and the UI can show the exact text first. AI never produces numbers, and its output is audited against
  the diff.

What it does **not** claim:

- The review sign-off is **tamper evidence**, not a PKI signature. The signing key is stored on the same
  machine (and travels inside an exported package so it can be verified elsewhere). Anyone with write access to
  the review store and its key can forge a signature.
- There are no user accounts or roles; the web app is for one person on their own computer. Do not expose it to
  a network.
- The review store (`reviews.db`) holds your reports and decisions about real models. Treat it as confidential
  and keep it out of version control.
